#!/usr/bin/env python3
"""
局域网文件下载服务器
使用方法: python file_server.py /path/to/directory
"""

import os
import sys
import mimetypes
import zipfile
import io
from pathlib import Path
from flask import Flask, send_file, jsonify, render_template_string, request
from werkzeug.utils import secure_filename
import socket

app = Flask(__name__)

# 全局变量存储根目录
ROOT_DIR = None

# HTML 前端模板
HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>局域网文件下载</title>
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }
        body {
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            padding: 20px;
        }
        .container {
            max-width: 1200px;
            margin: 0 auto;
            background: white;
            border-radius: 12px;
            box-shadow: 0 10px 40px rgba(0,0,0,0.2);
            overflow: hidden;
        }
        .header {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 30px;
            text-align: center;
        }
        .header h1 {
            font-size: 2em;
            margin-bottom: 10px;
        }
        .breadcrumb {
            background: #f8f9fa;
            padding: 15px 30px;
            border-bottom: 1px solid #dee2e6;
            display: flex;
            align-items: center;
            flex-wrap: wrap;
        }
        .breadcrumb-item {
            color: #667eea;
            text-decoration: none;
            margin-right: 8px;
            font-weight: 500;
            cursor: pointer;
        }
        .breadcrumb-item:hover {
            text-decoration: underline;
        }
        .breadcrumb-separator {
            margin-right: 8px;
            color: #6c757d;
        }
        .file-list {
            padding: 20px 30px;
        }
        .file-item {
            display: flex;
            align-items: center;
            padding: 15px;
            border-bottom: 1px solid #e9ecef;
            transition: background 0.2s;
        }
        .file-item:hover {
            background: #f8f9fa;
        }
        .file-icon {
            width: 40px;
            height: 40px;
            margin-right: 15px;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 24px;
        }
        .file-info {
            flex: 1;
            cursor: pointer;
        }
        .file-name {
            font-weight: 500;
            color: #333;
            margin-bottom: 5px;
        }
        .file-size {
            font-size: 0.85em;
            color: #6c757d;
        }
        .download-btn {
            background: #667eea;
            color: white;
            border: none;
            padding: 8px 16px;
            border-radius: 6px;
            cursor: pointer;
            font-size: 14px;
            display: flex;
            align-items: center;
            gap: 5px;
            transition: background 0.2s;
        }
        .download-btn:hover {
            background: #5568d3;
        }
        .download-btn:active {
            transform: scale(0.95);
        }
        .loading {
            text-align: center;
            padding: 40px;
            color: #6c757d;
        }
        .error {
            text-align: center;
            padding: 40px;
            color: #dc3545;
        }
        .empty {
            text-align: center;
            padding: 40px;
            color: #6c757d;
        }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>📁 局域网文件共享</h1>
            <p>点击文件夹进入，点击下载按钮获取文件</p>
        </div>
        <div class="breadcrumb" id="breadcrumb"></div>
        <div class="file-list" id="fileList">
            <div class="loading">加载中...</div>
        </div>
    </div>

    <script>
        let currentPath = '';

        function formatSize(bytes) {
            if (bytes === 0) return '0 B';
            if (bytes === -1) return '文件夹';
            const k = 1024;
            const sizes = ['B', 'KB', 'MB', 'GB'];
            const i = Math.floor(Math.log(bytes) / Math.log(k));
            return Math.round(bytes / Math.pow(k, i) * 100) / 100 + ' ' + sizes[i];
        }

        function getFileIcon(name, isDir) {
            if (isDir) return '📁';
            const ext = name.split('.').pop().toLowerCase();
            const iconMap = {
                'pdf': '📄',
                'doc': '📝', 'docx': '📝',
                'xls': '📊', 'xlsx': '📊',
                'ppt': '📽️', 'pptx': '📽️',
                'jpg': '🖼️', 'jpeg': '🖼️', 'png': '🖼️', 'gif': '🖼️',
                'mp4': '🎬', 'avi': '🎬', 'mov': '🎬',
                'mp3': '🎵', 'wav': '🎵',
                'zip': '🗜️', 'rar': '🗜️', '7z': '🗜️',
                'txt': '📃',
                'py': '🐍',
                'js': '📜',
                'html': '🌐',
            };
            return iconMap[ext] || '📄';
        }

        function updateBreadcrumb() {
            const breadcrumb = document.getElementById('breadcrumb');
            const parts = currentPath.split('/').filter(p => p);

            breadcrumb.innerHTML = '';

            const homeLink = document.createElement('span');
            homeLink.className = 'breadcrumb-item';
            homeLink.textContent = '🏠 根目录';
            homeLink.onclick = function() { loadFiles(''); };
            breadcrumb.appendChild(homeLink);

            let path = '';
            parts.forEach((part, index) => {
                const separator = document.createElement('span');
                separator.className = 'breadcrumb-separator';
                separator.textContent = '/';
                breadcrumb.appendChild(separator);

                path += '/' + part;
                const displayPath = path;

                const link = document.createElement('span');
                link.className = 'breadcrumb-item';
                link.textContent = part;
                link.onclick = function() { loadFiles(displayPath); };
                breadcrumb.appendChild(link);
            });
        }

        async function loadFiles(path = '') {
            currentPath = path;
            updateBreadcrumb();

            const fileList = document.getElementById('fileList');
            fileList.innerHTML = '<div class="loading">加载中...</div>';

            try {
                console.log('正在请求:', '/api/files?path=' + encodeURIComponent(path));
                const response = await fetch('/api/files?path=' + encodeURIComponent(path));
                console.log('响应状态:', response.status);

                const data = await response.json();
                console.log('返回数据:', data);

                if (!response.ok) {
                    throw new Error(data.error || '加载失败');
                }

                if (data.files.length === 0) {
                    fileList.innerHTML = '<div class="empty">此文件夹为空</div>';
                    return;
                }

                fileList.innerHTML = '';
                data.files.forEach(file => {
                    const icon = getFileIcon(file.name, file.is_dir);
                    const size = formatSize(file.size);
                    const fullPath = path ? path + '/' + file.name : file.name;

                    const fileItem = document.createElement('div');
                    fileItem.className = 'file-item';

                    const fileIcon = document.createElement('div');
                    fileIcon.className = 'file-icon';
                    fileIcon.textContent = icon;

                    const fileInfo = document.createElement('div');
                    fileInfo.className = 'file-info';
                    if (file.is_dir) {
                        fileInfo.style.cursor = 'pointer';
                        fileInfo.onclick = function() {
                            loadFiles(fullPath);
                        };
                    }

                    const fileName = document.createElement('div');
                    fileName.className = 'file-name';
                    fileName.textContent = file.name;

                    const fileSize = document.createElement('div');
                    fileSize.className = 'file-size';
                    fileSize.textContent = size;

                    fileInfo.appendChild(fileName);
                    fileInfo.appendChild(fileSize);

                    const downloadBtn = document.createElement('button');
                    downloadBtn.className = 'download-btn';
                    downloadBtn.innerHTML = '⬇️ 下载';
                    downloadBtn.onclick = function(e) {
                        e.stopPropagation();
                        downloadFile(fullPath, file.is_dir);
                    };

                    fileItem.appendChild(fileIcon);
                    fileItem.appendChild(fileInfo);
                    fileItem.appendChild(downloadBtn);

                    fileList.appendChild(fileItem);
                });
            } catch (error) {
                console.error('加载文件列表失败:', error);
                fileList.innerHTML = '<div class="error">错误: ' + error.message + '<br><small>请检查浏览器控制台查看详细信息</small></div>';
            }
        }

        function downloadFile(path, isDir) {
            const endpoint = isDir ? '/api/download_folder' : '/api/download';
            const url = endpoint + '?path=' + encodeURIComponent(path);
            window.location.href = url;
        }

        // 页面加载时获取文件列表
        loadFiles();
    </script>
</body>
</html>
"""


def get_local_ip():
    """获取本机局域网IP地址"""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except:
        return "127.0.0.1"


@app.route('/')
def index():
    """返回前端页面"""
    return render_template_string(HTML_TEMPLATE)


@app.route('/api/files')
def list_files():
    """列出指定路径下的文件和文件夹"""
    try:
        rel_path = request.args.get('path', '')
        full_path = os.path.join(ROOT_DIR, rel_path.lstrip('/'))

        # 安全检查：防止路径遍历攻击
        full_path = os.path.abspath(full_path)
        if not full_path.startswith(os.path.abspath(ROOT_DIR)):
            return jsonify({'error': '无效的路径'}), 403

        if not os.path.exists(full_path):
            return jsonify({'error': '路径不存在'}), 404

        if not os.path.isdir(full_path):
            return jsonify({'error': '不是一个目录'}), 400

        files = []
        for item in sorted(os.listdir(full_path)):
            item_path = os.path.join(full_path, item)
            is_dir = os.path.isdir(item_path)
            size = -1 if is_dir else os.path.getsize(item_path)

            files.append({
                'name': item,
                'is_dir': is_dir,
                'size': size
            })

        # 文件夹排在前面
        files.sort(key=lambda x: (not x['is_dir'], x['name'].lower()))

        return jsonify({'files': files})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/download')
def download_file():
    """下载单个文件"""
    try:
        rel_path = request.args.get('path', '')
        full_path = os.path.join(ROOT_DIR, rel_path.lstrip('/'))

        # 安全检查
        full_path = os.path.abspath(full_path)
        if not full_path.startswith(os.path.abspath(ROOT_DIR)):
            return jsonify({'error': '无效的路径'}), 403

        if not os.path.exists(full_path):
            return jsonify({'error': '文件不存在'}), 404

        if not os.path.isfile(full_path):
            return jsonify({'error': '不是一个文件'}), 400

        return send_file(full_path, as_attachment=True)
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/download_folder')
def download_folder():
    """下载整个文件夹（打包为 ZIP）"""
    try:
        rel_path = request.args.get('path', '')
        full_path = os.path.join(ROOT_DIR, rel_path.lstrip('/'))

        # 安全检查
        full_path = os.path.abspath(full_path)
        if not full_path.startswith(os.path.abspath(ROOT_DIR)):
            return jsonify({'error': '无效的路径'}), 403

        if not os.path.exists(full_path):
            return jsonify({'error': '文件夹不存在'}), 404

        if not os.path.isdir(full_path):
            return jsonify({'error': '不是一个文件夹'}), 400

        # 创建内存中的 ZIP 文件
        memory_file = io.BytesIO()
        with zipfile.ZipFile(memory_file, 'w', zipfile.ZIP_DEFLATED) as zf:
            for root, dirs, files in os.walk(full_path):
                for file in files:
                    file_path = os.path.join(root, file)
                    arcname = os.path.relpath(file_path, full_path)
                    zf.write(file_path, arcname)

        memory_file.seek(0)
        folder_name = os.path.basename(full_path) or 'download'

        return send_file(
            memory_file,
            mimetype='application/zip',
            as_attachment=True,
            download_name=f'{folder_name}.zip'
        )
    except Exception as e:
        return jsonify({'error': str(e)}), 500


def main():
    global ROOT_DIR

    if len(sys.argv) < 2:
        print("使用方法: python file_server.py /path/to/directory")
        sys.exit(1)

    ROOT_DIR = sys.argv[1]

    if not os.path.exists(ROOT_DIR):
        print(f"错误: 目录 '{ROOT_DIR}' 不存在")
        sys.exit(1)

    if not os.path.isdir(ROOT_DIR):
        print(f"错误: '{ROOT_DIR}' 不是一个目录")
        sys.exit(1)

    ROOT_DIR = os.path.abspath(ROOT_DIR)
    local_ip = get_local_ip()
    port = 5000

    print("=" * 60)
    print("🚀 局域网文件下载服务器已启动")
    print("=" * 60)
    print(f"📁 共享目录: {ROOT_DIR}")
    print(f"🌐 本机访问: http://127.0.0.1:{port}")
    print(f"🌐 局域网访问: http://{local_ip}:{port}")
    print("=" * 60)
    print("按 Ctrl+C 停止服务器")
    print()

    app.run(host='0.0.0.0', port=port, debug=False)


if __name__ == '__main__':
    main()