import psycopg2
from pathlib import Path
pwd = Path(r'd:/Thinvent/02_DataDetection_V/02_DataDetection/output/table_field_comments/detect_user_credentials.txt').read_text(encoding='utf-8').split('Password: ')[1].split('\n')[0]
conn = psycopg2.connect(host='127.0.0.1', port=5432, dbname='data_detect', user='detect_user', password=pwd)
cur = conn.cursor()
cur.execute('SELECT COUNT(*) FROM datasource_tables')
print('SELECT OK:', cur.fetchone()[0])
for op, sql in [
    ('UPDATE', "UPDATE data_sources SET description=description WHERE source_id='DS-20260403-B4160994'"),
    ('INSERT', "INSERT INTO data_sources(source_id,source_name,source_type) VALUES('test-ro','test','PG')"),
    ('DELETE', "DELETE FROM data_sources WHERE source_id='nonexist'"),
]:
    try:
        cur.execute(sql)
        conn.commit()
        print(op, 'UNEXPECTED ALLOWED')
    except Exception as e:
        conn.rollback()
        print(op, 'BLOCKED:', e.pgerror.strip() if hasattr(e,'pgerror') and e.pgerror else e)
conn.close()
