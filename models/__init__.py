# -*- coding: utf-8 -*-
"""
================================================================================
数据库初始化模块
================================================================================
这个模块负责创建和管理数据库连接，以及初始化数据库表结构。

💡 核心功能：
1. 创建数据库连接
2. 初始化所有数据表
3. 插入初始数据（如角色、部门等）

数据库结构说明：
- sys_role      : 系统角色表（固定5个角色）
- departments   : 部门表
- users         : 用户表
- leader_departments : 分管领导与部门关联表
- work_logs     : 工作日志表
- log_confirmations : 日志确认记录表
- report_status : 汇报状态表
- audit_logs    : 审计日志表
- smart_categories : 智能业务类别表

作者：Matrix Agent
日期：2026-02-01
"""

import sqlite3
import os
from datetime import datetime


# ==============================================================================
# 数据库配置
# ==============================================================================

# 获取项目根目录
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 数据库文件路径
DATABASE = os.path.join(PROJECT_ROOT, 'office.db')


# ==============================================================================
# 数据库连接管理
# ==============================================================================

def get_db():
    """
    获取数据库连接

    使用说明：
        这个函数在整个应用的任何地方都可以调用
        使用完后不需要手动关闭（用with语句或try-finally）

    示例：
        with get_db() as db:
            db.execute("SELECT * FROM users")
            # ...
        # 自动关闭连接

    返回：
        sqlite3.Connection: 数据库连接对象
    """
    conn = sqlite3.connect(DATABASE)
    # 设置row_factory，这样可以通过字段名访问数据（如 row['name']）
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """
    初始化数据库

    功能说明：
        1. 创建所有数据表（如果不存在）
        2. 插入初始数据（角色、部门、默认管理员）
        3. 创建索引以提高查询性能

    调用时机：
        - 应用启动时（app.py中调用）
        - 数据库结构变更时

    返回：
        None
    """
    # 连接数据库
    conn = get_db()
    cursor = conn.cursor()

    # ----------------------------------------------------------------------
    # 1. 创建系统角色表
    # ----------------------------------------------------------------------
    # 角色是固定的，不允许修改或删除
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS sys_role (
            id INTEGER PRIMARY KEY,           -- 角色ID（1-5）
            name TEXT UNIQUE NOT NULL         -- 角色名称
        )
    ''')

    # ----------------------------------------------------------------------
    # 2. 创建部门表
    # ----------------------------------------------------------------------
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS departments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,  -- 部门ID
            name TEXT UNIQUE NOT NULL,             -- 部门名称（唯一）
            sort_order INTEGER DEFAULT 999,        -- 排序值（越小越靠前）
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP  -- 创建时间
        )
    ''')

    # ----------------------------------------------------------------------
    # 3. 创建用户表
    # ----------------------------------------------------------------------
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,  -- 用户ID
            username TEXT UNIQUE NOT NULL,         -- 用户名（唯一）
            password TEXT NOT NULL,                -- 密码（SHA256哈希）
            real_name TEXT NOT NULL,               -- 真实姓名
            role INTEGER NOT NULL,                 -- 角色ID（外键）
            department INTEGER,                    -- 部门ID（外键，可为空）
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,  -- 创建时间
            last_login TIMESTAMP,                  -- 最后登录时间
            FOREIGN KEY (role) REFERENCES sys_role(id),
            FOREIGN KEY (department) REFERENCES departments(id) ON DELETE SET NULL
        )
    ''')

    # ----------------------------------------------------------------------
    # 4. 创建分管领导与部门关联表
    # ----------------------------------------------------------------------
    # 一个分管领导可以管理多个部门，一个部门只能有一个分管领导
    # 这是多对多关系
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS leader_departments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,  -- 记录ID
            leader_id INTEGER NOT NULL,            -- 分管领导ID
            department_id INTEGER NOT NULL,        -- 部门ID
            assigned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,  -- 分配时间
            UNIQUE(leader_id, department_id),      -- 防止重复分配
            FOREIGN KEY (leader_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY (department_id) REFERENCES departments(id) ON DELETE CASCADE
        )
    ''')

    # ----------------------------------------------------------------------
    # 5. 创建工作日志表
    # ----------------------------------------------------------------------
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS work_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,  -- 日志ID
            user_id INTEGER NOT NULL,              -- 填写人ID
            log_type TEXT DEFAULT '日常工作' CHECK(log_type IN (
                '日常工作', '阶段计划', '阶段总结', '专项工作'
            )),                                     -- 日志类型
            category TEXT NOT NULL,                -- 业务类别
            content TEXT,                          -- 工作内容
            data_value REAL,                       -- 数据值（用于统计）
            log_date DATE NOT NULL,                -- 工作日期
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,  -- 创建时间
            last_modified TIMESTAMP DEFAULT CURRENT_TIMESTAMP,  -- 最后修改时间
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        )
    ''')

    # ----------------------------------------------------------------------
    # 6. 创建日志确认记录表
    # ----------------------------------------------------------------------
    # 记录用户是否已确认查看某时间段的日志
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS log_confirmations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,  -- 记录ID
            user_id INTEGER NOT NULL,              -- 用户ID
            confirmation_type TEXT NOT NULL CHECK(confirmation_type IN (
                'daily', 'weekly', 'monthly', 'quarterly', 'half_year', 'yearly'
            )),                                     -- 确认类型（日/周/月/季度/半年/年）
            period_date DATE NOT NULL,             -- 对应时间段
            confirmed BOOLEAN DEFAULT 0,           -- 是否已确认
            confirmed_at TIMESTAMP,                -- 确认时间
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, confirmation_type, period_date),  -- 唯一约束
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        )
    ''')

    # ----------------------------------------------------------------------
    # 7. 创建汇报状态表
    # ----------------------------------------------------------------------
    # 记录检察长的忙闲状态
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS report_status (
            id INTEGER PRIMARY KEY AUTOINCREMENT,  -- 记录ID
            user_id INTEGER UNIQUE NOT NULL,       -- 用户ID（检察长）
            status TEXT NOT NULL CHECK(status IN (
                '繁忙', '空闲', '下班'
            )),                                     -- 状态
            last_update TIMESTAMP DEFAULT CURRENT_TIMESTAMP,  -- 最后更新时间
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        )
    ''')

    # ----------------------------------------------------------------------
    # 8. 创建审计日志表
    # ----------------------------------------------------------------------
    # 记录所有重要操作，便于追溯
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS audit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,  -- 记录ID
            user_id INTEGER NOT NULL,              -- 操作人ID
            action TEXT NOT NULL,                  -- 操作类型
            target_type TEXT,                      -- 操作对象类型
            target_id INTEGER,                     -- 操作对象ID
            details TEXT,                          -- 详细信息
            ip_address TEXT,                       -- IP地址
            user_agent TEXT,                       -- 浏览器信息
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    ''')

    # ----------------------------------------------------------------------
    # 9. 创建智能业务类别表
    # ----------------------------------------------------------------------
    # 自动记录用户使用的业务类别，提供智能建议
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS smart_categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,  -- 记录ID
            category TEXT NOT NULL,                -- 原始类别
            normalized_category TEXT NOT NULL,     -- 标准化类别
            user_id INTEGER,                       -- 用户ID（可为空表示全局）
            department_id INTEGER,                 -- 部门ID（可为空）
            usage_count INTEGER DEFAULT 1,         -- 使用次数
            last_used TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(category, normalized_category, user_id)
        )
    ''')

    # ----------------------------------------------------------------------
    # 10. 插入初始数据
    # ----------------------------------------------------------------------

    # 插入角色（如果不存在）
    cursor.execute("SELECT COUNT(*) FROM sys_role")
    if cursor.fetchone()[0] == 0:
        roles = [
            (1, '检察长'),       # 最高领导，查看所有数据
            (2, '分管领导'),     # 分管多个部门
            (3, '部门负责人'),   # 管理本部门
            (4, '普通干警'),     # 普通工作人员
            (5, '系统管理员'),   # 管理用户和部门
        ]
        cursor.executemany("INSERT INTO sys_role (id, name) VALUES (?, ?)", roles)
        print("✓ 已插入系统角色数据")

    # 插入初始部门（如果不存在）
    cursor.execute("SELECT COUNT(*) FROM departments")
    if cursor.fetchone()[0] == 0:
        departments = [
            ('办公室', 10),
            ('政治部', 20),
            ('第一检察部', 30),
            ('第二检察部', 40),
            ('第三检察部', 50),
            ('民事检察部', 60),
            ('第四检察部', 70),
            ('第五检察部', 80),
            ('检察业务管理部', 90),
        ]
        for name, order in departments:
            cursor.execute(
                "INSERT INTO departments (name, sort_order) VALUES (?, ?)",
                (name, order)
            )
        print("✓ 已插入初始部门数据")

    # 创建默认管理员账号（如果不存在）
    # 初始密码：123456
    cursor.execute("SELECT COUNT(*) FROM users WHERE username='admin'")
    if cursor.fetchone()[0] == 0:
        from utils.helpers import hash_password
        admin_hash = hash_password('123456')
        cursor.execute(
            "INSERT INTO users (username, password, real_name, role) VALUES (?, ?, ?, ?)",
            ('admin', admin_hash, '系统管理员', 5)
        )
        print("✓ 已创建默认管理员账号（用户名: admin，密码: 123456）")

    # ----------------------------------------------------------------------
    # 11. 创建索引（提高查询性能）
    # ----------------------------------------------------------------------

    # 工作日志常用查询索引
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_work_logs_user_date ON work_logs(user_id, log_date)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_work_logs_category ON work_logs(category)")

    # 用户相关索引
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_users_department ON users(department)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_users_role ON users(role)")

    # 确认记录索引
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_log_confirmations_user ON log_confirmations(user_id, confirmation_type)")

    # 提交事务
    conn.commit()
    conn.close()

    print("=" * 60)
    print("数据库初始化完成！")
    print(f"数据库文件位置: {DATABASE}")
    print("=" * 60)


# ==============================================================================
# 数据库维护工具函数
# ==============================================================================

def backup_db(backup_path=None):
    """
    备份数据库

    参数：
        backup_path: 备份文件路径，默认为数据库目录下的backup目录

    返回：
        str: 备份文件路径
    """
    import shutil

    if backup_path is None:
        backup_dir = os.path.join(PROJECT_ROOT, 'backups')
        os.makedirs(backup_dir, exist_ok=True)
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        backup_path = os.path.join(backup_dir, f'office_backup_{timestamp}.db')

    shutil.copy2(DATABASE, backup_path)
    return backup_path


def reset_db():
    """
    重置数据库（危险操作！）

    功能：
        删除现有数据库并重新创建
        会清除所有数据！

    警告：此操作不可恢复！
    """
    global DATABASE

    import os

    # 备份现有数据库
    if os.path.exists(DATABASE):
        backup_path = backup_db()
        print(f"已备份现有数据库到: {backup_path}")
        os.remove(DATABASE)

    # 重新初始化
    init_db()
    print("数据库已重置！")


# ==============================================================================
# 直接运行测试
# ==============================================================================

if __name__ == '__main__':
    print("正在初始化数据库...")
    init_db()
    print("初始化完成！")

    # 测试连接
    try:
        with get_db() as db:
            # 检查角色
            roles = db.execute("SELECT * FROM sys_role").fetchall()
            print(f"\n当前系统角色 ({len(roles)} 个):")
            for role in roles:
                print(f"  - {role['id']}: {role['name']}")

            # 检查部门
            depts = db.execute("SELECT * FROM departments ORDER BY sort_order").fetchall()
            print(f"\n当前部门 ({len(depts)} 个):")
            for dept in depts:
                print(f"  - {dept['name']} (排序: {dept['sort_order']})")

            # 检查管理员
            admin = db.execute("SELECT * FROM users WHERE username='admin'").fetchone()
            if admin:
                print(f"\n管理员账号已创建:")
                print(f"  - 用户名: {admin['username']}")
                print(f"  - 姓名: {admin['real_name']}")

    except Exception as e:
        print(f"错误: {e}")
