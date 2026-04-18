from flask import Flask, render_template, request, jsonify, Response
from flask_cors import CORS
import requests
import json
import subprocess
import sys
import threading
import time

app = Flask(__name__)
CORS(app)

# Ollama API 配置
OLLAMA_API = "http://localhost:11434"

# 全局配置
config = {
    "current_model": None,
    "think_mode": False,  # 思考模式（深度推理）
    "web_search": False,   # 联网搜索
    "temperature": 0.7,
    "max_tokens": 2048
}

# 会话历史
conversation_history = []

def get_available_models():
    """获取已安装的模型列表"""
    try:
        response = requests.get(f"{OLLAMA_API}/api/tags", timeout=5)
        if response.status_code == 200:
            data = response.json()
            models = data.get("models", [])
            # 打印调试信息
            print(f"找到 {len(models)} 个模型: {[m['name'] for m in models]}")
            return [{"name": m["name"], "size": m["size"]} for m in models]
        else:
            print(f"API返回错误状态码: {response.status_code}")
    except Exception as e:
        print(f"获取模型失败: {e}")
    return []

def pull_model(model_name):
    """下载新模型"""
    try:
        response = requests.post(f"{OLLAMA_API}/api/pull", 
                                 json={"name": model_name}, 
                                 stream=True)
        return response.status_code == 200
    except:
        return False

def chat_with_ollama(messages, stream=False):
    """与Ollama进行对话"""
    try:
        # 构建请求
        payload = {
            "model": config["current_model"],
            "messages": messages,
            "stream": stream,
            "options": {
                "temperature": config["temperature"],
                "num_predict": config["max_tokens"]
            }
        }
        
        # 如果开启思考模式，添加系统提示
        if config["think_mode"]:
            payload["messages"].insert(0, {
                "role": "system",
                "content": "请进行深度思考，逐步推理，给出详细的分析过程。"
            })
        
        # 如果开启联网搜索，添加提示（需要模型支持或外部搜索API）
        if config["web_search"]:
            # 这里需要接入实际的搜索API，示例使用模拟
            payload["messages"].insert(0, {
                "role": "system",
                "content": "如果需要最新信息，请说明你可以搜索网络，但当前为演示模式。"
            })
        
        response = requests.post(f"{OLLAMA_API}/api/chat", 
                                json=payload, 
                                stream=stream)
        
        if stream:
            return response
        else:
            return response.json()
    except Exception as e:
        return {"error": str(e)}

def search_web(query):
    """联网搜索功能（需要配置搜索API）"""
    # 这里可以接入：Bing API, Google Custom Search, 或 DuckDuckGo
    # 示例使用 DuckDuckGo 的免费API（需要安装 duckduckgo-search）
    try:
        from duckduckgo_search import DDGS
        with DDGS() as ddgs:
            results = list(ddgs.text(query, max_results=5))
            return results
    except ImportError:
        return []
    except Exception as e:
        return []

@app.route('/')
def index():
    """主页面"""
    return render_template('index.html')

@app.route('/api/models', methods=['GET'])
def get_models():
    """获取模型列表"""
    models = get_available_models()
    return jsonify({"models": models, "current": config["current_model"]})

@app.route('/api/models/switch', methods=['POST'])
def switch_model():
    """切换模型"""
    data = request.get_json()
    model_name = data.get("model")
    
    # 检查模型是否存在
    models = get_available_models()
    if any(m["name"] == model_name for m in models):
        config["current_model"] = model_name
        return jsonify({"success": True, "current_model": model_name})
    return jsonify({"success": False, "error": "模型不存在"}), 400

@app.route('/api/models/pull', methods=['POST'])
def pull_new_model():
    """下载新模型"""
    data = request.get_json()
    model_name = data.get("model")
    
    def generate():
        try:
            response = requests.post(f"{OLLAMA_API}/api/pull",
                                    json={"name": model_name},
                                    stream=True)
            for line in response.iter_lines():
                if line:
                    yield f"data: {line.decode('utf-8')}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'error': str(e)})}\n\n"
    
    return Response(generate(), mimetype="text/event-stream")

@app.route('/api/config', methods=['GET', 'POST'])
def config_settings():
    """获取/更新配置"""
    global config
    
    if request.method == 'GET':
        return jsonify({
            "current_model": config["current_model"],
            "think_mode": config["think_mode"],
            "web_search": config["web_search"],
            "temperature": config["temperature"],
            "max_tokens": config["max_tokens"]
        })
    
    data = request.get_json()
    if "think_mode" in data:
        config["think_mode"] = data["think_mode"]
    if "web_search" in data:
        config["web_search"] = data["web_search"]
    if "temperature" in data:
        config["temperature"] = float(data["temperature"])
    if "max_tokens" in data:
        config["max_tokens"] = int(data["max_tokens"])
    
    return jsonify({"success": True, "config": config})

@app.route('/api/chat', methods=['POST'])
def chat():
    """对话接口"""
    data = request.get_json()
    user_message = data.get("message", "")
    
    if not config["current_model"]:
        return jsonify({"error": "请先选择模型"}), 400
    
    # 保存用户消息
    conversation_history.append({"role": "user", "content": user_message})
    
    # 如果开启联网搜索，先进行搜索
    search_results = []
    if config["web_search"]:
        search_results = search_web(user_message)
        if search_results:
            context = "\n\n搜索结果：\n"
            for i, result in enumerate(search_results[:3], 1):
                context += f"{i}. {result.get('title', '')}: {result.get('body', '')}\n"
            conversation_history.append({"role": "system", "content": context})
    
    # 调用Ollama
    response = chat_with_ollama(conversation_history, stream=False)
    
    if "error" in response:
        return jsonify({"error": response["error"]}), 500
    
    assistant_message = response.get("message", {}).get("content", "")
    conversation_history.append({"role": "assistant", "content": assistant_message})
    
    return jsonify({
        "response": assistant_message,
        "search_results": search_results if config["web_search"] else None
    })

@app.route('/api/chat/stream', methods=['POST'])
def chat_stream():
    """流式对话接口"""
    data = request.get_json()
    user_message = data.get("message", "")
    
    if not config["current_model"]:
        return jsonify({"error": "请先选择模型"}), 400
    
    conversation_history.append({"role": "user", "content": user_message})
    
    def generate():
        response = chat_with_ollama(conversation_history, stream=True)
        full_response = ""
        
        for line in response.iter_lines():
            if line:
                try:
                    chunk = json.loads(line)
                    if "message" in chunk and "content" in chunk["message"]:
                        content = chunk["message"]["content"]
                        full_response += content
                        yield f"data: {json.dumps({'content': content})}\n\n"
                    
                    if chunk.get("done", False):
                        conversation_history.append({"role": "assistant", "content": full_response})
                        yield f"data: {json.dumps({'done': True})}\n\n"
                except:
                    pass
        
        yield "data: [DONE]\n\n"
    
    return Response(generate(), mimetype="text/event-stream")

@app.route('/api/history', methods=['GET', 'DELETE'])
def manage_history():
    """管理对话历史"""
    if request.method == 'GET':
        return jsonify({"history": conversation_history})
    
    # DELETE: 清空历史
    conversation_history.clear()
    return jsonify({"success": True})

@app.route('/api/check', methods=['GET'])
def check_ollama():
    """检查Ollama服务状态"""
    try:
        response = requests.get(f"{OLLAMA_API}/api/tags", timeout=2)
        if response.status_code == 200:
            return jsonify({"status": "running", "version": response.json().get("version", "unknown")})
    except:
        pass
    return jsonify({"status": "stopped"}), 503

if __name__ == '__main__':
    # 初始尝试获取模型
    models = get_available_models()
    if models:
        config["current_model"] = models[0]["name"]
    
    app.run(debug=True, port=5000)