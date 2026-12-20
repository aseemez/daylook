"""Offline acceptance tests for evidence, hour boundaries, and durable corrections."""
from datetime import datetime, timedelta
from pathlib import Path
import json
import pytest
from fastapi.testclient import TestClient
from daylook import config, settings
from daylook.events import CaptureEvent, EventBatch, load_events
from daylook.local_analysis import analyze_batches, classify
from daylook.agents.memory import MemoryAgent
from daylook.pipeline import Pipeline
from daylook.timeline import hourly_timeline
from daylook.api.main import app, get_memory


def block(start='09:30', end='10:30', seconds=3600, **kw):
    return dict(id=1, start=f'2026-12-03T{start}:00', end=f'2026-12-03T{end}:00',
                label='Testing a project', app_name='Cursor', category='coding',
                duration_seconds=seconds, source_event_ids=['e1'], **kw)


def test_hour_boundary_conserves_time():
    data = hourly_timeline('2026-12-03', [block()])
    assert len(data['hours']) == 24
    assert data['tracked_seconds'] == 3600
    assert data['hours'][9]['tracked_seconds'] == 1800
    assert data['hours'][10]['tracked_seconds'] == 1800
    assert data['hours'][10]['entries'][0]['start'].endswith('10:00:00')


def test_manual_overlap_wins_without_double_count():
    derived = block(start='09:00', end='10:00')
    manual = {**block(start='09:15', end='09:45', seconds=1800), 'id':2, 'manual':True, 'category':'meeting'}
    data = hourly_timeline('2026-12-03', [derived, manual])
    assert data['tracked_seconds'] == 3600
    assert data['time_by_category'] == {'coding':1800, 'meeting':1800}


def test_legacy_sparse_block_does_not_become_full_hours():
    data = hourly_timeline('2026-12-03', [block(start='09:00', end='13:00', seconds=900)])
    assert data['tracked_seconds'] == 900
    assert all(h['tracked_seconds'] <= 3600 for h in data['hours'])


def test_cross_device_time_is_not_mac_time():
    assert hourly_timeline('2026-12-03', [block(source='iphone')])['tracked_seconds'] == 0


def test_no_credit_after_midnight():
    b = block(start='23:59', end='23:59', seconds=120)
    b['end']='2026-12-04T00:01:00'
    assert hourly_timeline('2026-12-03', [b])['tracked_seconds'] == 60


def test_invalid_blocks_do_not_break_day():
    assert hourly_timeline('2026-12-03', [block(seconds=-3), {'start':'bad'}])['tracked_seconds'] == 0


@pytest.mark.parametrize('app,title,category', [
    ('Safari','Linear algebra lecture - YouTube','research'),
    ('Cursor','app.py — my project','coding'),
    ('Safari','Wikipedia — oscillators','research'),
    ('Safari','Unknown website','other'),
    ('Slack','General','communication'),
])
def test_classify_conservative(app,title,category):
    label, cat, detail = classify(app,title)
    assert cat == category
    assert label == title


def test_idle_gap_is_not_credited(tmp_path):
    events = [CaptureEvent('e1','2026-12-03T09:00:00','Cursor','main.py'),
              CaptureEvent('e2','2026-12-03T12:00:00','Cursor','main.py')]
    blocks = analyze_batches([EventBatch('b',tuple(events))],pending_dir=tmp_path)[0].blocks
    assert sum(b.duration_seconds for b in blocks) == 24
    assert len(blocks) == 2


def test_terminal_sample_is_bounded_at_midnight(tmp_path):
    event=CaptureEvent('e','2026-12-03T23:59:58','Cursor','main.py')
    b=analyze_batches([EventBatch('b',(event,))],pending_dir=tmp_path)[0].blocks[0]
    assert b.duration_seconds == 2
    assert b.end == '2026-12-04T00:00:00'


def test_short_tasks_keep_their_identity(tmp_path):
    events=[CaptureEvent('e1','2026-12-03T09:00:00','Cursor','main.py'),
            CaptureEvent('e2','2026-12-03T09:00:05','Slack','Messages'),
            CaptureEvent('e3','2026-12-03T09:00:10','Cursor','main.py')]
    blocks=analyze_batches([EventBatch('b',tuple(events))],pending_dir=tmp_path)[0].blocks
    assert [b.app_name for b in blocks] == ['Cursor','Slack','Cursor']
    assert [b.duration_seconds for b in blocks] == [5,5,12]


def test_malformed_files_do_not_block_valid_events(tmp_path):
    CaptureEvent('valid','2026-12-03T09:00:00','Cursor','main.py').write_sidecar(tmp_path)
    (tmp_path/'broken.json').write_text('{broken')
    (tmp_path/'escape.json').write_text(json.dumps(dict(event_id='../escape',timestamp='2026-12-03T09:00:00',app_name='a',window_title='b')))
    (tmp_path/'badtime.json').write_text(json.dumps(dict(event_id='e',timestamp='bad',app_name='a',window_title='b')))
    assert [e.event_id for e in load_events(tmp_path)] == ['valid']
    assert (tmp_path/'broken.json').exists()


def test_default_pipeline_is_free_and_preserves_edits(monkeypatch):
    config.ensure_dirs()
    monkeypatch.setattr('daylook.local_analysis.read_screen_text',lambda _: {})
    mem=MemoryAgent()
    pipe=Pipeline(mem)
    start=datetime(2026,12,3,9,0)
    def add(i):
        event=CaptureEvent(f'e{i}',(start+timedelta(seconds=12*i)).isoformat(),'Cursor','app.py')
        event.write_sidecar(config.pending_dir())
    add(0); add(1)
    pipe.process_day()
    first=mem.get_blocks('2026-12-03')[0]
    add(2); pipe.process_day()
    assert mem.get_blocks('2026-12-03')[0]['id'] == first['id']
    mem.update_block(first['id'], label='My corrected task')
    add(3); pipe.process_day()
    corrected=mem.store.get_block(first['id'])
    assert corrected['label']=='My corrected task' and corrected['manual']
    assert sum(b['duration_seconds'] for b in mem.get_blocks('2026-12-03')) == 48
    mem.close()


def test_delete_survives_retry():
    mem=MemoryAgent(); b=block()
    mem.persist_day({'date':'2026-12-03','blocks':[b]},'test')
    first=mem.get_blocks('2026-12-03')[0]
    mem.delete_block(first['id'])
    mem.persist_day({'date':'2026-12-03','blocks':[b]},'retry')
    assert mem.get_blocks('2026-12-03') == []
    mem.close()


def test_api_hours_export_and_midnight_entry():
    c=TestClient(app)
    assert c.get('/journal/not-a-date/hours').status_code == 400
    response=c.post('/journal/2026-12-03/blocks',json={'start':'23:30','end':'24:00','label':'=SUM(A1)','category':'writing'})
    assert response.status_code==200
    hours=c.get('/journal/2026-12-03/hours').json()
    assert hours['tracked_seconds']==1800
    csv=c.get('/journal/2026-12-03/export')
    assert "'=SUM(A1)" in csv.text
    assert 'attachment' in csv.headers['content-disposition']


def test_local_model_failure_falls_back(monkeypatch):
    from daylook import local_model
    monkeypatch.setattr(local_model,'_request',lambda *a,**k: (_ for _ in ()).throw(OSError('offline')))
    assert local_model.suggest([{'app':'Cursor','title':'main.py','screen_text':''}]) == {}
    assert local_model._last['state']=='idle'


def test_local_model_validates_and_caches(monkeypatch):
    from daylook import local_model
    calls=[]
    def reply(path,payload=None,timeout=3):
        calls.append(payload)
        return {'message':{'content':json.dumps({'tasks':[{'id':0,'label':'Review tests','category':'review'}, {'id':99,'label':'Invented','category':'coding'}]})}}
    monkeypatch.setattr(local_model,'_request',reply)
    contexts=[{'app':'Cursor','title':'test.py','screen_text':'assert expected'}]
    result=local_model.suggest(contexts)
    assert result=={0:{'label':'Review tests','category':'review'}}
    assert local_model.suggest(contexts)==result and len(calls)==1
    assert calls[0]['keep_alive']==0 and calls[0]['think'] is False
    assert calls[0]['options']['num_thread']==2


def test_split_view_uses_focused_pid_not_z_order():
    from daylook.capture_script.real_capture import select_window
    windows=[{'kCGWindowLayer':0,'kCGWindowOwnerPID':10,'kCGWindowOwnerName':'Safari','kCGWindowName':'Background pane'},
             {'kCGWindowLayer':0,'kCGWindowOwnerPID':20,'kCGWindowOwnerName':'Cursor','kCGWindowName':'Focused editor'}]
    assert select_window(windows,20)['kCGWindowName']=='Focused editor'
    assert select_window(windows,99) is None
    assert select_window(windows)['kCGWindowOwnerName']=='Safari'


def test_external_monitor_and_partially_offscreen_window():
    from daylook.capture_script.real_capture import clipped_window_region
    desktop={'left':-1920,'top':0,'width':3840,'height':1080}
    result=clipped_window_region({'X':-2100,'Y':40,'Width':1000,'Height':1200},desktop)
    assert result=={'left':-1920,'top':40,'width':820,'height':1040}
    assert clipped_window_region({'X':4000,'Y':0,'Width':500,'Height':500},desktop) is None


def test_window_selection_ignores_chrome_tooltip():
    from daylook.capture_script.real_capture import select_window

    chrome = {"kCGWindowLayer": 0, "kCGWindowOwnerName": "Google Chrome", "kCGWindowOwnerPID": 14}
    tooltip = {**chrome, "kCGWindowBounds": {"Width": 66, "Height": 20}}
    page = {**chrome, "kCGWindowBounds": {"Width": 1200, "Height": 800},
            "kCGWindowName": "Read research documentation"}

    assert select_window([tooltip, page], 14) is page


def test_packaged_self_test_uses_temporary_data(monkeypatch,tmp_path):
    from daylook.launcher import main
    monkeypatch.setenv('DAYLOOK_HOME',str(tmp_path/'untouched'))
    assert main(['--self-test'])==0
    assert not (tmp_path/'untouched').exists()


def test_api_preserves_seconds_when_editing_a_short_block():
    client = TestClient(app)
    created = client.post('/journal/2026-12-03/blocks', json={
        'start': '09:59:56',
        'end': '10:00:08',
        'label': 'Review a small change',
    })
    assert created.status_code == 200
    block_id = created.json()['block']['id']
    edited = client.patch(f'/journal/2026-12-03/blocks/{block_id}', json={
        'label': 'Review test output',
        'end': '10:00:09',
    })
    assert edited.status_code == 200
    assert edited.json()['block']['duration_seconds'] == 13


def test_two_hours_of_foreground_polls_include_work_between_images(tmp_path):
    from daylook.capture_script.real_capture import FocusClock
    start = datetime(2026, 12, 6, 1)
    events = []
    clock = FocusClock(lambda e, img: events.append(e), interval=12, max_poll_gap=3)
    for second in range(7201):
        key = ('Chrome', 'Explain Struct Chapter')
        if 1600 <= second < 1604:
            key = ('Obsidian', 'Study notes')
        clock.observe(key, start + timedelta(seconds=second))
    clock.stop()
    # Independent batches emulate the once-a-minute journal update.
    blocks = []
    for i in range(0, len(events), 5):
        batch = EventBatch(str(i), tuple(events[i:i+5]))
        blocks.extend(b.to_dict() for b in analyze_batches([batch], tmp_path)[0].blocks)
    timeline = hourly_timeline('2026-12-06', [dict(b, id=i) for i, b in enumerate(blocks)])
    assert [timeline['hours'][h]['tracked_seconds'] for h in (1, 2)] == [3600, 3600]
    assert timeline['time_by_app'] == {'Chrome': 7196, 'Obsidian': 4}
    assert timeline['time_by_category'] == {'research': 7196, 'writing': 4}


def test_clock_closes_on_pause_and_stall_and_splits_midnight():
    from daylook.capture_script.real_capture import FocusClock
    start = datetime(2026, 12, 5, 23, 59, 58)
    events = []
    clock = FocusClock(lambda event, image: events.append(event), 12, 3)
    for offset in (0, 1, 2, 3, 34, 35):
        clock.observe(('Chrome', 'A'), start + timedelta(seconds=offset))
    clock.stop()
    for offset in (37, 38):
        clock.observe(('Chrome', 'A'), start + timedelta(seconds=offset))
    clock.stop()
    assert [(e.dt-start, datetime.fromisoformat(e.observed_end)-start) for e in events] == [
        (timedelta(seconds=a), timedelta(seconds=b)) for a,b in [(0,2),(2,3),(34,35),(37,38)]]


def test_slow_image_does_not_stop_observing_or_attach_to_a_later_task():
    from threading import Event
    from daylook.capture_script.real_capture import WindowFrames
    release = Event()
    frames = WindowFrames(lambda key: (release.wait(3), key)[1])
    try:
        frames.poll('Chrome', 0)
        first = frames.future
        frames.poll('Obsidian', 1)
        assert frames.take() is None
        release.set()
        first.result(timeout=1)
        frames.poll('Obsidian', 2)
        assert frames.take() is None
    finally:
        release.set()
        frames.close()


def test_study_page_outranks_incidental_text_and_video_platform():
    assert classify('Chrome', 'Explain Struct Chapter 🔊', 'Mail')[0:2] == ('Explain Struct Chapter', 'research')
    assert classify('Chrome', 'Introduction to Linked Lists (Data Structures & Algorithms #5) - YouTube')[1] == 'research'


def test_modern_app_rules_and_idle_pause_setting(tmp_path, monkeypatch):
    assert classify('Antigravity', 'capstone — real_capture.py')[1] == 'coding'
    assert classify('Google Chrome', 'EE2000 Lab 3 - Canvas')[1] == 'research'
    assert classify('Google Chrome', 'Home / X', 'GitHub pull request calendar')[1] == 'social'
    assert classify('Google Chrome', 'taoki on X: "some post" / X', 'research paper')[1] == 'social'
    monkeypatch.setenv('DAYLOOK_HOME', str(tmp_path))
    c = TestClient(app)
    assert c.get('/settings').json()['idle_pause_minutes'] == 0
    assert c.post('/settings', json={'idle_pause_minutes': 15}).json()['idle_pause_minutes'] == 15
    assert c.post('/settings', json={'idle_pause_minutes': -1}).status_code == 422


def test_single_instance_lock_blocks_second_holder(tmp_path, monkeypatch):
    import fcntl
    from daylook import launcher
    monkeypatch.setenv('DAYLOOK_HOME', str(tmp_path))
    lock_file = (tmp_path / 'daylook.lock').open('a+')
    try:
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert launcher._acquire_instance_lock() is False
    finally:
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
        lock_file.close()


def test_multidevice_union_never_double_counts_overlap():
    # Mac 21:00-21:30 (1800s) + iPhone 21:10-21:40 (1800s) + iPad 21:15-21:25 (600s)
    # True wall-clock union is 21:00-21:40 = 2400s (40m), NEVER 4200s (70m)!
    blocks = [
        {**block(start='21:00', end='21:30', seconds=1800), 'source': 'mac', 'id': 1},
        {**block(start='21:10', end='21:40', seconds=1800), 'source': 'iphone', 'app_name': 'X', 'id': 2},
        {**block(start='21:15', end='21:25', seconds=600), 'source': 'ipad', 'app_name': 'GoodNotes', 'id': 3},
    ]
    all_view = hourly_timeline('2026-12-03', blocks, device='all')
    assert all_view['available_devices'] == ['mac', 'iphone', 'ipad']
    assert all_view['device_totals'] == {'mac': 1800, 'iphone': 1800, 'ipad': 600}
    assert all_view['combined_seconds'] == 2400
    assert all_view['tracked_seconds'] == 2400
    assert all_view['overlap_seconds'] == 1800
    assert all_view['hours'][21]['tracked_seconds'] == 2400
    assert all(h['tracked_seconds'] <= 3600 for h in all_view['hours'])

    # Per-device views stay cleanly segregated
    assert hourly_timeline('2026-12-03', blocks, device='iphone')['tracked_seconds'] == 1800
    assert hourly_timeline('2026-12-03', blocks, device='ipad')['tracked_seconds'] == 600
    assert hourly_timeline('2026-12-03', blocks, device='mac')['tracked_seconds'] == 1800


def test_screentime_distinguishes_iphone_and_ipad_and_splits_midnight(tmp_path, monkeypatch):
    import sqlite3
    from daylook.capture_script import screentime_import as st

    db = tmp_path / 'kc.db'
    conn = sqlite3.connect(db)
    conn.executescript(
        'CREATE TABLE ZSOURCE (Z_PK INTEGER PRIMARY KEY, ZDEVICEID TEXT);'
        'CREATE TABLE ZSYNCPEER (Z_PK INTEGER PRIMARY KEY, ZDEVICEID TEXT, ZMODEL TEXT);'
        'CREATE TABLE ZOBJECT (Z_PK INTEGER PRIMARY KEY, ZSTREAMNAME TEXT, ZVALUESTRING TEXT,'
        ' ZSTARTDATE REAL, ZENDDATE REAL, ZSOURCE INTEGER);'
    )
    conn.execute("INSERT INTO ZSOURCE VALUES (1, 'DEV-IPHONE'), (2, 'DEV-IPAD')")
    conn.execute("INSERT INTO ZSYNCPEER VALUES (1, 'DEV-IPHONE', 'iPhone16,2'), (2, 'DEV-IPAD', 'iPad14,3')")
    offset = 978307200
    t_start = datetime(2026, 12, 15, 23, 50, 0).timestamp() - offset
    t_end = datetime(2026, 12, 16, 0, 10, 0).timestamp() - offset
    t_ipad0 = datetime(2026, 12, 15, 20, 0, 0).timestamp() - offset
    t_ipad1 = datetime(2026, 12, 15, 20, 20, 0).timestamp() - offset
    conn.execute("INSERT INTO ZOBJECT VALUES (1, '/app/usage', 'com.atebits.Tweetie2', ?, ?, 1)", (t_start, t_end))
    conn.execute("INSERT INTO ZOBJECT VALUES (2, '/app/usage', 'com.goodnotesapp.x', ?, ?, 2)", (t_ipad0, t_ipad1))
    conn.commit()
    conn.close()

    monkeypatch.setattr(st, 'local_device_uuid', lambda: 'DEV-MAC')
    by_day = st.usage_to_blocks_by_day(st.read_app_usage(db), min_seconds=15)
    assert set(by_day) == {'2026-12-15', '2026-12-16'}
    dec15 = {(b['source'], b['app_name']): b['duration_seconds'] for b in by_day['2026-12-15']}
    dec16 = {(b['source'], b['app_name']): b['duration_seconds'] for b in by_day['2026-12-16']}
    assert dec15 == {('iphone', 'X'): 600, ('ipad', 'GoodNotes'): 1200}
    assert dec16 == {('iphone', 'X'): 600}
