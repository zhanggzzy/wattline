"""Bounded read-only timetable from assignment spans and persisted alerts."""
from datetime import datetime, timedelta, time, UTC
import sqlite3


DAY = 86_400_000
MAX_WINDOW = 94 * DAY
MAX_EPOCH = 253402214400000


def window(zone, now, period, start, end, first, last, week):
    if (start is None) != (end is None) or (first is None) != (last is None):
        raise ValueError('schedule_invalid_range')
    if sum((start is not None, first is not None, period == 'day' or week != 0)) > 1:
        raise ValueError('schedule_invalid_range')
    if start is not None:
        if end <= start or end-start > MAX_WINDOW:
            raise ValueError('schedule_invalid_range')
        step = (end-start+6)//7
        return [*range(start,end,step),end]
    if period == 'day':
        return [now-DAY+i*4*3_600_000 for i in range(7)]
    if first is None:
        today = datetime.fromtimestamp(now/1000,zone).date()
        first = today - timedelta(days=today.weekday()) + timedelta(weeks=week)
        last = first + timedelta(days=6)
    total = (last-first).days+1
    if not 1 <= total <= 93:
        raise ValueError('schedule_invalid_range')
    step = (total+13)//14
    choices = [*range(0,total,step),total]
    return [round(datetime.combine(first+timedelta(days=i),time.min,zone).timestamp()*1000) for i in choices]


def read_schedule(history, selected, start, end, now):
    """selected is [(kind, stable_key, tuple of public alert resource ids)]."""
    with history.connect(read=True) as db:
        db.row_factory = sqlite3.Row
        enabled = db.execute('SELECT tracking_enabled_at FROM assignment_history_meta WHERE id=1').fetchone()[0]
        result = {}
        for kind,key,source_ids in selected:
            spans = []
            stop = min(end,now)
            if max(start,enabled) < stop:
                for item in db.execute("""SELECT id,entry_kind,person_id,person_name_snapshot,start_known,
                        observed_baseline_at,started_at,ended_at FROM resource_assignment_spans
                    WHERE resource_kind=? AND resource_key=?
                      AND coalesce(started_at,observed_baseline_at) < ?
                      AND (ended_at IS NULL OR ended_at > ?)
                    ORDER BY coalesce(started_at,observed_baseline_at),id""", (kind,key,stop,start)):
                    row = dict(item)
                    row['from'] = max(start, row['started_at'] if row['start_known'] else row['observed_baseline_at'])
                    row['to'] = min(stop,row['ended_at'] if row['ended_at'] is not None else stop)
                    if row['to'] > row['from']:
                        spans.append(row)
            marks, active = [], None
            params = ','.join('?' for _ in source_ids)
            for row in db.execute(f"""SELECT id,severity,rule,first_at,last_at,recovered_at,closed_at
                 FROM alerts WHERE resource IN ({params})
                   AND ((recovered_at IS NULL AND closed_at IS NULL) OR
                        (first_at < ? AND coalesce(recovered_at,closed_at) > ?))
                 ORDER BY first_at,id""", (*source_ids,stop,start)):
                till = row['recovered_at'] if row['recovered_at'] is not None else row['closed_at']
                if till is None:
                    active = row['id']
                left,right = max(start,row['first_at']),min(stop,till if till is not None else stop)
                if left < right:
                    marks.append({'id':row['id'],'severity':row['severity'],'rule':row['rule'],'from':left,'to':right})
            result[(kind,key)] = {'spans':spans,'anomalies':marks,'active_alert_id':active}
    return enabled,result
