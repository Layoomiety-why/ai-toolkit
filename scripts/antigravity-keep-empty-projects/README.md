# Antigravity 左侧栏空项目常驻（Sidecar）

## 解决什么问题？

在 Antigravity App 左侧栏中，即使将分组方式设为「按项目分组」，如果某个本地项目下当前没有任何未归档对话，该项目也会从左侧栏消失，只能在新建对话时从下拉框重新选择。

本工具是一个基于 Antigravity 原生 **Sidecar** 机制的轻量后台脚本（纯 Python 标准库，无第三方依赖）：

- **自动补位（零额度消耗）**：每 3 秒本地巡检 `~/.gemini/config/projects/`，发现普通本地项目下没有未归档对话时，自动补 1 条不发 prompt 的空白占位对话（`📌 空项目占位`），让项目常驻左侧栏。
- **自动归档隐藏**：一旦该项目下出现真实对话，自动将占位对话归档隐藏；等以后真实对话清空/归档后，再自动取消归档复用同一条占位对话，不产生重复垃圾对话。
- **防误归档保护**：如果你直接点进占位对话发了消息或修改了标题，脚本会立刻将其视为真实对话，绝不会自动归档。
- **自动跳过内部项目**：自动忽略带有 `sidecar` 字段的系统/插件托管项目（如 `swarm/swarm_board`）。

## 安装与启用

### 1. 放置文件

将本目录下的 `sidecar.json` 和 `keep_projects.py` 复制到：

```text
~/.gemini/config/sidecars/keep-empty-projects/
```

*(Windows 路径示例：`C:\Users\<你的用户名>\.gemini\config\sidecars\keep-empty-projects\`)*

> **注意**：`sidecar.json` 中的 `"command"` 默认为 `"python"`。如果系统里是 `python3`（macOS / Linux），或 Windows 上需要指定绝对路径（如 `C:\\Program Files\\Python310\\python.exe`），请按本机环境修改 `sidecar.json`。

### 2. 开启 Sidecar

方式一（图形界面）：打开 Antigravity 左侧栏 **自动化（Automations）**，找到 **空项目侧边栏常驻** 并开启。

方式二（直接改配置）：在 `~/.gemini/config/config.json` 的 `"sidecars"` 字段中添加：

```json
{
  "sidecars": {
    "keep-empty-projects": {
      "enabled": true
    }
  }
}
```

### 3. 查看运行日志

日志由 Antigravity 自动保存在：

```text
~/.gemini/antigravity/sidecar_data/keep-empty-projects/logs/sidecar.log
```
