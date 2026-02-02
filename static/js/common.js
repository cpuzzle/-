/**
 * =============================================================================
 * 检察院内部办公平台 - 公共JavaScript
 * =============================================================================
 *
 * 💡 说明：
 *     这个文件包含整个应用的公共JavaScript函数
 *     每个页面都会加载这个文件
 *
 * 作者：Matrix Agent
 * 日期：2026-02-01
 */


// =============================================================================
// 1. 通用工具函数
// =============================================================================

/**
 * 显示确认对话框
 * @param {string} message - 要显示的消息
 * @returns {boolean} - 用户点击确定返回true，取消返回false
 */
function confirmDelete(message) {
    return confirm(message || '确定要删除吗？此操作不可恢复！');
}


/**
 * 显示提示消息
 * @param {string} message - 消息内容
 * @param {string} type - 消息类型：success, error, warning, info
 */
function showMessage(message, type) {
    // 创建消息元素
    const div = document.createElement('div');
    div.className = 'message message-' + (type || 'info');
    div.textContent = message;

    // 设置样式
    Object.assign(div.style, {
        position: 'fixed',
        top: '80px',
        right: '20px',
        padding: '15px 25px',
        borderRadius: '8px',
        color: 'white',
        fontSize: '14px',
        zIndex: '9999',
        animation: 'slideIn 0.3s ease',
        backgroundColor: type === 'success' ? '#28a745' :
                         type === 'error' ? '#dc3545' :
                         type === 'warning' ? '#ffc107' : '#17a2b8',
        color: type === 'warning' ? '#333' : 'white'
    });

    // 添加动画样式
    if (!document.getElementById('messageStyles')) {
        const style = document.createElement('style');
        style.id = 'messageStyles';
        style.textContent = `
            @keyframes slideIn {
                from { transform: translateX(100%); opacity: 0; }
                to { transform: translateX(0); opacity: 1; }
            }
            @keyframes slideOut {
                from { transform: translateX(0); opacity: 1; }
                to { transform: translateX(100%); opacity: 0; }
            }
        `;
        document.head.appendChild(style);
    }

    // 添加到页面
    document.body.appendChild(div);

    // 3秒后自动消失
    setTimeout(function() {
        div.style.animation = 'slideOut 0.3s ease';
        setTimeout(function() {
            div.remove();
        }, 300);
    }, 3000);
}


// =============================================================================
// 2. 表单验证
// =============================================================================

/**
 * 验证表单是否填写完整
 * @param {HTMLFormElement} form - 要验证的表单
 * @returns {boolean} - 验证通过返回true
 */
function validateForm(form) {
    const required = form.querySelectorAll('[required]');
    for (let input of required) {
        if (!input.value.trim()) {
            const label = input.previousElementSibling;
            const name = label ? label.textContent.replace('*', '').trim() : input.name;
            alert('请填写' + name);
            input.focus();
            return false;
        }
    }
    return true;
}


/**
 * 验证密码长度
 * @param {string} password - 密码
 * @param {number} minLength - 最小长度
 * @returns {boolean}
 */
function validatePasswordLength(password, minLength) {
    return password.length >= minLength;
}


// =============================================================================
// 3. AJAX请求封装
// =============================================================================

/**
 * 发送GET请求
 * @param {string} url - 请求URL
 * @returns {Promise}
 */
function get(url) {
    return fetch(url).then(response => response.json());
}


/**
 * 发送POST请求
 * @param {string} url - 请求URL
 * @param {Object} data - 发送的数据
 * @returns {Promise}
 */
function post(url, data) {
    return fetch(url, {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json'
        },
        body: JSON.stringify(data)
    }).then(response => response.json());
}


// =============================================================================
// 4. URL参数处理
// =============================================================================

/**
 * 获取URL参数
 * @param {string} name - 参数名
 * @returns {string|null}
 */
function getUrlParam(name) {
    const urlParams = new URLSearchParams(window.location.search);
    return urlParams.get(name);
}


/**
 * 设置URL参数
 * @param {string} name - 参数名
 * @param {string} value - 参数值
 */
function setUrlParam(name, value) {
    const urlParams = new URLSearchParams(window.location.search);
    urlParams.set(name, value);
    window.history.replaceState({}, '', '?' + urlParams.toString());
}


// =============================================================================
// 5. 时间显示
// =============================================================================

/**
 * 更新时间显示（每秒钟更新）
 */
function updateTime() {
    const timeElements = document.querySelectorAll('.current-time, .server-time');
    if (timeElements.length > 0) {
        const now = new Date();
        timeElements.forEach(function(el) {
            el.textContent = now.toLocaleString('zh-CN');
        });
    }
}

// 每秒钟更新时间
if (document.querySelector('.current-time')) {
    setInterval(updateTime, 1000);
}


// =============================================================================
// 6. 页面加载完成后的初始化
// =============================================================================

document.addEventListener('DOMContentLoaded', function() {
    // 自动消失的提示消息
    const messages = document.querySelectorAll('.auto-hide-message');
    messages.forEach(function(msg) {
        setTimeout(function() {
            msg.style.opacity = '0';
            setTimeout(function() {
                msg.remove();
            }, 300);
        }, 3000);
    });

    // 自动聚焦到第一个输入框
    const firstInput = document.querySelector('input:not([type="hidden"])');
    if (firstInput && !firstInput.value) {
        firstInput.focus();
    }
});


// =============================================================================
// 7. 导出功能（通用）
// =============================================================================

/**
 * 导出数据为CSV格式
 * @param {Array} data - 数据数组
 * @param {Array} headers - 表头数组
 * @param {string} filename - 文件名
 */
function exportCSV(data, headers, filename) {
    // 创建CSV内容
    let csv = headers.join(',') + '\n';

    data.forEach(function(row) {
        let rowData = headers.map(function(header) {
            let value = row[header] || '';
            // 处理包含逗号或引号的值
            if (typeof value === 'string' && (value.includes(',') || value.includes('"'))) {
                value = '"' + value.replace(/"/g, '""') + '"';
            }
            return value;
        });
        csv += rowData.join(',') + '\n';
    });

    // 创建下载链接
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const link = document.createElement('a');
    link.href = URL.createObjectURL(blob);
    link.download = filename + '.csv';
    link.click();
}


/**
 * 打印当前页面
 */
function printPage() {
    window.print();
}


// =============================================================================
// 8. 调试工具
// =============================================================================

/**
 * 输出日志到控制台（仅开发环境）
 * @param {...any} args - 要输出的内容
 */
function log() {
    if (window.DEBUG_MODE !== false) {
        console.log.apply(console, arguments);
    }
}
