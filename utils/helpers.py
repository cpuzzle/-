# -*- coding: utf-8 -*-
"""
================================================================================
辅助函数模块
================================================================================
这个模块包含整个应用中常用的辅助函数。

💡 包含功能：
1. 密码加密和验证
2. 日期范围计算
3. 角色权限判断
4. 数据格式化
5. 审计日志记录

作者：Matrix Agent
日期：2026-02-01
"""

import hashlib
from datetime import datetime, timedelta
from functools import wraps


# ==============================================================================
# 密码处理函数
# ==============================================================================

def hash_password(password):
    """
    对密码进行SHA256哈希加密

    功能说明：
        将明文密码转换为哈希值存储，确保密码安全
        即使数据库被泄露，攻击者也无法直接获取原始密码

    参数：
        password (str): 明文密码

    返回：
        str: 哈希后的密码（64位十六进制字符串）

    示例：
        >>> hashed = hash_password("123456")
        >>> print(hashed)
        8d969eef6ecad3c29a3a629280e686cf0c3f5d5a86aff3ca12020c923adc6c92
    """
    return hashlib.sha256(password.encode()).hexdigest()


def verify_password(stored_password, input_password):
    """
    验证密码是否正确

    功能说明：
        将用户输入的密码进行哈希后，与存储的哈希值比对

    参数：
        stored_password (str): 数据库中存储的哈希密码
        input_password (str): 用户输入的明文密码

    返回：
        bool: 密码正确返回True，否则返回False

    示例：
        >>> stored = hash_password("123456")
        >>> verify_password(stored, "123456")
        True
        >>> verify_password(stored, "wrong")
        False
    """
    return stored_password == hash_password(input_password)


# ==============================================================================
# 日期范围计算函数
# ==============================================================================

def calculate_date_range(period, base_date=None):
    """
    计算指定时间周期的日期范围

    功能说明：
        根据传入的时间周期（日/周/月/季度/半年/年）
        计算对应的开始日期和结束日期

    参数：
        period (str): 时间周期
            - 'day'   : 一天
            - 'week'  : 一周
            - 'month' : 一个月
            - 'quarter': 一个季度
            - 'half_year': 半年
            - 'year'  : 一年
        base_date (datetime/str): 基准日期，默认为当前日期

    返回：
        dict: 包含 'start' 和 'end' 键的字典
            {'start': '2024-01-01', 'end': '2024-01-31'}

    示例：
        >>> calculate_date_range('month')
        {'start': '2024-02-01', 'end': '2024-02-29'}

        >>> calculate_date_range('week', '2024-03-15')
        {'start': '2024-03-11', 'end': '2024-03-17'}
    """
    # 如果没有指定基准日期，使用当前日期
    if base_date is None:
        base_date = datetime.now()
    elif isinstance(base_date, str):
        base_date = datetime.strptime(base_date, '%Y-%m-%d')

    # 根据不同周期计算日期范围
    if period == 'day':
        # 一天：开始和结束都是当天
        start_date = base_date.strftime('%Y-%m-%d')
        end_date = start_date

    elif period == 'week':
        # 一周：从周一开始，到周日结束
        # weekday() 返回0-6，0表示周一
        start_date = (base_date - timedelta(days=base_date.weekday()))
        end_date = (base_date + timedelta(days=6 - base_date.weekday()))
        start_date = start_date.strftime('%Y-%m-%d')
        end_date = end_date.strftime('%Y-%m-%d')

    elif period == 'month':
        # 一个月：从月初到月末
        start_date = base_date.replace(day=1)
        if base_date.month == 12:
            # 12月的话，下一年1月1日减1天就是12月31日
            end_date = base_date.replace(year=base_date.year + 1, month=1, day=1)
        else:
            end_date = base_date.replace(month=base_date.month + 1, day=1)
        end_date = (end_date - timedelta(days=1)).strftime('%Y-%m-%d')
        start_date = start_date.strftime('%Y-%m-%d')

    elif period == 'quarter':
        # 一个季度
        # 计算当前日期属于第几个季度
        quarter = (base_date.month - 1) // 3 + 1
        # 季度的开始月份：3*quarter-2
        start_date = datetime(base_date.year, 3 * quarter - 2, 1)
        # 季度的结束月份：3*quarter
        end_month = 3 * quarter
        if end_month == 12:
            end_date = datetime(base_date.year + 1, 1, 1) - timedelta(days=1)
        else:
            end_date = datetime(base_date.year, end_month + 1, 1) - timedelta(days=1)
        start_date = start_date.strftime('%Y-%m-%d')
        end_date = end_date.strftime('%Y-%m-%d')

    elif period == 'half_year':
        # 半年：上半年1-6月，下半年7-12月
        if base_date.month <= 6:
            start_date = datetime(base_date.year, 1, 1)
            end_date = datetime(base_date.year, 6, 30)
        else:
            start_date = datetime(base_date.year, 7, 1)
            end_date = datetime(base_date.year, 12, 31)
        start_date = start_date.strftime('%Y-%m-%d')
        end_date = end_date.strftime('%Y-%m-%d')

    elif period == 'year':
        # 整年：从1月1日到12月31日
        start_date = datetime(base_date.year, 1, 1).strftime('%Y-%m-%d')
        end_date = datetime(base_date.year, 12, 31).strftime('%Y-%m-%d')

    else:
        # 未知周期，默认返回当天
        start_date = base_date.strftime('%Y-%m-%d')
        end_date = start_date

    return {'start': start_date, 'end': end_date}


def get_today_str():
    """
    获取今天的日期字符串

    返回：
        str: 格式为 'YYYY-MM-DD' 的日期字符串

    示例：
        >>> get_today_str()
        '2024-03-15'
    """
    return datetime.now().strftime('%Y-%m-%d')


def format_datetime(dt_str):
    """
    格式化日期时间字符串

    参数：
        dt_str: 日期时间字符串或datetime对象

    返回：
        str: 格式化的字符串
    """
    if isinstance(dt_str, str):
        try:
            dt = datetime.strptime(dt_str, '%Y-%m-%d %H:%M:%S')
        except ValueError:
            try:
                dt = datetime.strptime(dt_str, '%Y-%m-%d')
            except ValueError:
                return dt_str
    else:
        dt = dt_str

    return dt.strftime('%Y-%m-%d %H:%M')


# ==============================================================================
# 角色和权限相关函数
# ==============================================================================

# 角色名称映射
ROLE_NAMES = {
    1: '检察长',
    2: '分管领导',
    3: '部门负责人',
    4: '普通干警',
    5: '系统管理员'
}


def get_role_name(role_id):
    """
    根据角色ID获取角色名称

    参数：
        role_id (int): 角色ID（1-5）

    返回：
        str: 角色名称，如果不存在返回'未知角色'
    """
    return ROLE_NAMES.get(role_id, '未知角色')


def can_edit_all_logs(role):
    """
    判断是否可以编辑所有日志

    参数：
        role (int): 角色ID

    返回：
        bool: 检察长返回True，其他人返回False
    """
    return role == 1


def can_delete_all_logs(role):
    """
    判断是否可以删除所有日志

    参数：
        role (int): 角色ID

    返回：
        bool: 检察长返回True，其他人只能删除自己的日志
    """
    return role == 1


def can_view_all_departments(role, managed_departments=None):
    """
    判断是否可以查看所有部门的数据

    参数：
        role (int): 角色ID
        managed_departments (list): 管理的部门ID列表

    返回：
        bool: 检察长和管理员返回True
    """
    return role in [1, 5]


def can_manage_users(role):
    """
    判断是否可以管理用户

    参数：
        role (int): 角色ID

    返回：
        bool: 只有系统管理员可以管理用户
    """
    return role == 5


def can_manage_departments(role):
    """
    判断是否可以管理部门

    参数：
        role (int): 角色ID

    返回：
        bool: 只有系统管理员可以管理部门
    """
    return role == 5


# ==============================================================================
# 格式化函数
# ==============================================================================

def format_number(num, decimals=2):
    """
    格式化数字

    参数：
        num: 数字
        decimals: 小数位数

    返回：
        str: 格式化后的字符串
    """
    if num is None:
        return '-'
    if isinstance(num, float):
        return f"{num:.{decimals}f}"
    return str(num)


def truncate_text(text, max_length=50):
    """
    截断文本，超出部分用省略号表示

    参数：
        text: 要截断的文本
        max_length: 最大长度

    返回：
        str: 截断后的文本
    """
    if not text:
        return ''
    if len(text) <= max_length:
        return text
    return text[:max_length] + '...'


def get_status_class(status):
    """
    获取状态对应的CSS类名

    参数：
        status (str): 状态文字

    返回：
        str: CSS类名
    """
    status_map = {
        '繁忙': 'status-busy',
        '空闲': 'status-free',
        '下班': 'status-off',
    }
    return status_map.get(status, 'status-off')


# ==============================================================================
# 简单日志和审计函数（供非路由代码使用）
# ==============================================================================

def log_action_simple(user_id, action, details=''):
    """
    简单记录操作（仅打印到控制台）

    注意：在Flask应用中请使用装饰器模块中的log_audit函数

    参数：
        user_id: 用户ID
        action: 操作类型
        details: 详细信息
    """
    from datetime import datetime
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    print(f"[{timestamp}] 用户{user_id}: {action} - {details}")


# ==============================================================================
# 测试代码
# ==============================================================================

if __name__ == '__main__':
    print("=" * 60)
    print("辅助函数模块测试")
    print("=" * 60)

    # 测试密码哈希
    print("\n1. 密码哈希测试:")
    test_pwd = "123456"
    hashed = hash_password(test_pwd)
    print(f"   原始密码: {test_pwd}")
    print(f"   哈希结果: {hashed}")
    print(f"   验证结果: {verify_password(hashed, test_pwd)}")

    # 测试日期范围计算
    print("\n2. 日期范围计算测试:")
    test_cases = ['day', 'week', 'month', 'quarter', 'half_year', 'year']
    for period in test_cases:
        result = calculate_date_range(period)
        print(f"   {period:10}: {result['start']} ~ {result['end']}")

    # 测试角色名称
    print("\n3. 角色名称测试:")
    for role_id, name in ROLE_NAMES.items():
        print(f"   角色{role_id}: {name}")

    print("\n" + "=" * 60)
    print("测试完成！")
    print("=" * 60)
