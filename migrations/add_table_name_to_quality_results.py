"""
添加 table_name 和 field_name 字段到 data_quality_results 表
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from app import create_app, db
from sqlalchemy import text

def upgrade():
    conn = db.engine.connect()
    
    try:
        with conn.begin() as transaction:
            conn.execute(text("""
                ALTER TABLE data_quality_results 
                ADD COLUMN IF NOT EXISTS table_name VARCHAR(100);
            """))
            
            conn.execute(text("""
                ALTER TABLE data_quality_results 
                ADD COLUMN IF NOT EXISTS field_name VARCHAR(100);
            """))
            
            transaction.commit()
            print("成功添加 table_name 和 field_name 字段到 data_quality_results 表")
            
    except Exception as e:
        print(f"添加字段失败: {str(e)}")
        if 'conn' in locals():
            conn.close()
        raise e

def downgrade():
    conn = db.engine.connect()
    
    try:
        with conn.begin() as transaction:
            conn.execute(text("""
                ALTER TABLE data_quality_results 
                DROP COLUMN IF EXISTS table_name;
            """))
            
            conn.execute(text("""
                ALTER TABLE data_quality_results 
                DROP COLUMN IF EXISTS field_name;
            """))
            
            transaction.commit()
            print("成功移除 table_name 和 field_name 字段")
            
    except Exception as e:
        print(f"移除字段失败: {str(e)}")
        if 'conn' in locals():
            conn.close()
        raise e

if __name__ == '__main__':
    app = create_app()
    with app.app_context():
        upgrade()
