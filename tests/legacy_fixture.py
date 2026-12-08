def drop_post_v13_fixture_tables(db):
    for table in ('feishu_delivery', 'feishu_seen', 'feishu_channel'):
        db.execute(f'DROP TABLE IF EXISTS {table}')
