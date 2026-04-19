# GUI for Ollama

为 [Ollama](https://ollama.com/) 提供的轻量级、可配置的 Web 图形界面。

## 项目目标

在使用 Ollama 运行本地大语言模型时，命令行界面不够直观，且无法方便地调整模型参数（如温度、种子等）。本项目旨在提供一个简洁的 Web 界面，解决这些问题。

## 核心功能

- 图形化界面管理本地模型
- 支持调整常用生成参数（如 temperature, seed, top_p 等）
- 对话历史保存与查看
- 轻量级后端，基于 FastAPI 构建
