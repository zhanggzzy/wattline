def drop_post_v13_fixture_tables(db):
    for table in ('resource_tasks', 'work_tasks', 'resource_assignment_spans', 'resource_change_log', 'assignment_history_meta', 'feishu_delivery', 'feishu_seen', 'feishu_channel'):
        db.execute(f'DROP TABLE IF EXISTS {table}')
