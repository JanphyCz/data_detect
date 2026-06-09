"""
添加敏感数据探查的新字段迁移
"""
from app import create_app, db
from sqlalchemy import inspect, text

def upgrade():
    """添加新字段到 sensitive_field_detections 表"""
    with create_app().app_context():
        table_name = 'sensitive_field_detections'
        inspector = inspect(db.engine)
        if not inspector.has_table(table_name):
            print(f"表 {table_name} 不存在，跳过字段迁移")
            return

        columns = {col['name'] for col in inspector.get_columns(table_name)}
        with db.engine.begin() as conn:
            if 'total_score' not in columns:
                conn.execute(text("ALTER TABLE sensitive_field_detections ADD COLUMN total_score DOUBLE PRECISION DEFAULT 0"))
                print("字段 total_score 添加成功")
            else:
                print("字段 total_score 已存在，跳过")

            if 'dimension_scores' not in columns:
                conn.execute(text("ALTER TABLE sensitive_field_detections ADD COLUMN dimension_scores TEXT"))
                print("字段 dimension_scores 添加成功")
            else:
                print("字段 dimension_scores 已存在，跳过")

def downgrade():
    """回滚迁移"""
    with create_app().app_context():
        table_name = 'sensitive_field_detections'
        inspector = inspect(db.engine)
        if not inspector.has_table(table_name):
            print(f"表 {table_name} 不存在，跳过回滚")
            return

        columns = {col['name'] for col in inspector.get_columns(table_name)}
        with db.engine.begin() as conn:
            if 'total_score' in columns:
                conn.execute(text("ALTER TABLE sensitive_field_detections DROP COLUMN total_score"))
                print("字段 total_score 删除成功")
            else:
                print("字段 total_score 不存在，跳过")

            if 'dimension_scores' in columns:
                conn.execute(text("ALTER TABLE sensitive_field_detections DROP COLUMN dimension_scores"))
                print("字段 dimension_scores 删除成功")
            else:
                print("字段 dimension_scores 不存在，跳过")

if __name__ == '__main__':
    upgrade()
