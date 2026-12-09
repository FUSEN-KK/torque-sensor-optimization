# 扭矩传感器仿真优化 Skill

用于从 CAD 和实际工况出发，用 SOLIDWORKS 与 Ansys 优化梁式或辐条式扭矩传感器。支持刚度、桥路灵敏度、强度和串扰比较，以及对入围尺寸的有限元复算。

## 下载与使用

- [下载 v1.0.0 完整 ZIP](dist/torque-sensor-optimization-v1.0.0.zip) · [SHA-256](dist/torque-sensor-optimization-v1.0.0.zip.sha256)
- [部署与安装说明](DEPLOYMENT.md)
- [其他本地 Agent 的启动提示词](RUN_WITH_AGENT.md)
- [SKILL.md](SKILL.md)

ZIP 包含完整的 `torque-sensor-optimization` 目录。解压后按部署说明安装到 Codex 或 Claude Code，或将目录路径交给可调用本机工具的 Agent。完整仿真需要接收者提供 CAD 及相应软件许可证。已验证的 Windows 组合为 SOLIDWORKS 2024、Ansys 2025 R1 和 Python 3.12。
