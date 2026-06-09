"""
添加 match_degree 字段到 sensitive_field_detections 表
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.models import db
from sqlalchemy import text

def upgrade():
    """添加 match_degree 字段到 sensitive_field_detections 表"""
    from app.main import app
    with app.app_context():
        conn = db.engine.connect()
        try:
            result = conn.execute(text("SELECT column_name FROM information_schema.columns WHERE table_name = 'sensitive_field_detections' AND column_name = 'match_degree'"))
            if result.fetchone() is None:
                conn.execute(text("ALTER TABLE sensitive_field_detections ADD COLUMN match_degree VARCHAR(10)"))
                conn.commit()
                print("字段 match_degree 添加成功")
            else:
                print("字段 match_degree 已存在，跳过")
        except Exception as e:
            conn.rollback()
            print(f"添加字段时出错: {e}")
            raise
        finally:
            conn.close()

def downgrade():
    """回滚 match_degree 字段"""
    from app.main import app
    with app.app_context():
        conn = db.engine.connect()
        try:
            result = conn.execute(text("SELECT column_name FROM information_schema.columns WHERE table_name = 'sensitive_field_detections' AND column_name = 'match_degree'"))
            if result.fetchone() is not None:
                conn.execute(text("ALTER TABLE sensitive_field_detections DROP COLUMN match_degree"))
                conn.commit()
                print("字段 match_degree 删除成功")
            else:
                print("字段 match_degree 不存在，跳过")
        except Exception as e:
            conn.rollback()
            print(f"删除字段时出错: {e}")
            raise
        finally:
            conn.close()

if __name__ == '__main__':
    upgrade()
