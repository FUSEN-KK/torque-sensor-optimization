# 扭矩传感器仿真优化 Skill 部署与安装

版本 1.0.0 · 保存并解压整个 `torque-sensor-optimization` 目录。模型入口为 [SKILL.md](SKILL.md)，交给其他本地 Agent 时可附上 [启动提示词](RUN_WITH_AGENT.md)。

## 1. 选部署模式

| 需要完成的工作 | 接收者的运行环境 |
| --- | --- |
| 参数化、CAD/FEM、真有限元复算 | 有本地终端和文件权限的 Agent，运行在装有相应 CAD 和 Ansys 的 Windows x64 机器上，或有工具能调用该机器。 |
| 从已求解的 CSV 拟合、验证和搜索 | 装有 Python 3.12 的执行环境，能读取 CSV 和脚本。有限点池需要 NumPy，连续设计域的 NSGA-II 分支另用 pymoo。 |
| 审阅方案和仿真报告 | 可读 Markdown/CSV 的模型即可。仅有聊天或隔离的代码运行环境时，使用已归档数据，真实 CAD 和求解由许可证所在的执行机完成。 |

实测组合为 Windows x64、SOLIDWORKS 2024（32.5）、Ansys Workbench/Mechanical/MAPDL 2025 R1（v251）、Windows PowerShell 5.1 和 Python 3.12 x64。其他版本先按第 4 节验收。SOLIDWORKS COM 需要以与已打开 SOLIDWORKS 相同的 Windows 用户和交互式桌面运行。远程使用时，Agent 的终端、CAD 会话和项目副本需能访问同一执行机的文件。

## 2. 安装本地软件

1. **SOLIDWORKS。** 用厂商安装管理器安装桌面版并配置个人或网络许可证。启动 SOLIDWORKS，确认能打开零件。随安装提供的 `SolidWorks.Interop.sldworks.dll` 与 `SolidWorks.Interop.swconst.dll` 用于调用官方 COM，非默认安装位置通过 CAD 脚本的 `-InteropDirectory` 传入。 [SOLIDWORKS 2024 安装说明](https://help.solidworks.com/2024/english/SolidWorks/install_guide/c_install_admin_overview.htm?id=36.0.0)
2. **Ansys。** 从厂商安装介质安装 Workbench、Mechanical 和可用的 MAPDL 求解器，配置本机许可证或组织授权的许可证服务器。需要 SOLIDWORKS 原生参数回写时，用对应版本的 CAD Configuration Manager 核对 CAD 接口。若许可包含 DesignXplorer，另验证 RSO 中拟合与原生 MOGA 更新。Ansys 官方 journal、Mechanical 脚本或 PyMechanical 可以直接运行，MCP 为可选连接层。 [Ansys 2025 R1 安装指南](https://ansyshelp.ansys.com/public/Views/Secured/corp/v251/en/pdf/Ansys_Inc._Installation_Guides.pdf) · [PyMechanical 运行方式](https://mechanical.docs.pyansys.com/version/stable/getting_started/running_mechanical.html)
3. **Python 数值环境。** 在解压后的 Skill 目录中，或任意可写位置，创建独立 venv。Windows 上先确认使用的是实际 Python 3.12 可执行程序。若安装了 Python 启动器可用下面的 `py` 命令，也可将首行替换为 `& '实际 Python 3.12 路径' -m venv .venv`。MCP 有自己的依赖，不与优化脚本共用环境。
   
   ```powershell
   py -3.12 -m venv .venv
   & .\.venv\Scripts\python.exe -m pip install -r .\requirements.txt
   & .\.venv\Scripts\python.exe -m pip check
   ```

包内提供源代码、模板、依赖清单、合成数值自检和可求解的圆轴测试输入。设备端软件安装介质、许可证和实际零件工程由接收者提供。

## 3. 安装到模型客户端

从解压后的 Skill 目录运行下列**一条**命令。项目范围选择时，将 `C:\cases\sensor-project` 替换为实际项目路径。安装脚本只复制 Skill，遇到内容不同的同名版本会给出目标路径，便于先备份或选择新的安装位置。

| 客户端 | 用户级位置 | 项目级位置 | 调用 |
| --- | --- | --- | --- |
| Codex CLI / Desktop | `~/.agents/skills/` | `<project>/.agents/skills/` | `$torque-sensor-optimization` |
| Claude Code | `~/.claude/skills/` | `<project>/.claude/skills/` | `/torque-sensor-optimization` |
| 其他本地 Agent | 客户端支持的技能目录，或可读取的任意目录 | 同左 | 给 Agent 本目录的绝对路径并要求先读 `SKILL.md` |

[Codex 技能目录说明](https://developers.openai.com/api/reference/cli#use-the-cli-from-a-coding-agent) · [Claude Code Skills 目录和调用](https://code.claude.com/docs/en/skills)

```powershell
.\Install-Skill.ps1 -Client Codex -Scope User
.\Install-Skill.ps1 -Client Codex -Scope Project -ProjectDirectory 'C:\cases\sensor-project'
.\Install-Skill.ps1 -Client ClaudeCode -Scope User
.\Install-Skill.ps1 -Client ClaudeCode -Scope Project -ProjectDirectory 'C:\cases\sensor-project'
.\Install-Skill.ps1 -Client Manual -SkillRoot 'C:\agent-skills'
```

也可手工复制整个 `torque-sensor-optimization` 目录到表中位置，让 `SKILL.md` 成为技能目录的直接子文件。只安装一份需要生效的版本。若客户端已有如 `~/.codex/skills/` 的旧副本，先核对客户端实际发现的版本与路径。新开项目会话后检查技能名称、入口文件和引用资源。只读文件型客户端使用 [启动提示词](RUN_WITH_AGENT.md)。Windows PowerShell 默认限制本地脚本时可手工复制，或按本机规则使用一次进程级脚本启动参数。

## 4. 逐层自检

按实际需要运行相应检查。命令中的 Python 来自第 2 节建好的 venv。

```powershell
# 读回 SOLIDWORKS、Ansys、Workbench 及 MAPDL 的本机安装
& .\scripts\Test-TorqueEnvironment.ps1

# 合成数据测试：取点、留出验证、可行点池和约束 NSGA-II
& .\.venv\Scripts\python.exe .\scripts\self_test.py --nsga

# 新建一次性目录并跑真实的 MAPDL 圆轴扭转测试
& .\.venv\Scripts\python.exe .\scripts\self_test.py --nsga `
    --mapdl 'C:\Program Files\ANSYS Inc\v251\ansys\bin\winx64\ANSYS251.exe' `
    --out (Join-Path $env:TEMP ('torque-smoke-' + [Guid]::NewGuid().ToString('N')))
```

将 MAPDL 路径替换成读回的实际可执行文件。若系统临时目录含非 ASCII 字符，为求解选择路径较短、可写、尚未创建的 ASCII 输出目录。自检报告保存 `self_test_results.json`，求解分支还保存输入、`solver.out` 和 `*.rst`。圆轴算例以理论转角和反力矩平衡验收，门槛分别为 5% 和 0.1%。实测 v251 算例包含 6505 个二次四面体单元，转角约 0.38464 mrad，反力矩为 −1000 N·mm。 [MAPDL 批处理启动参数](https://ansyshelp.ansys.com/public/Views/Secured/corp/v251/en/ans_ope/Hlp_G_OPE3_1.html)

CAD 回写另用一个自包含的 SLDPRT 零件副本，按 [COM 长度驱动说明](references/environment-cad.md#cad-适配与现成的长度驱动入口) 验证实际尺寸读回。Workbench 许可、活动会话、CAD 参数刷新及 DesignXplorer 分别检查。圆轴测试通过证明本机 MAPDL 能完成该静力工况。正式传感器仍需按实际几何做 BASE 和首点、选面校验和网格收敛。

## 5. 可选安装 Workbench MCP

第三方 CAE-Agent-Hub 的 Workbench MCP 需独立安装。先由接收者确认所用提交的许可。已验证的旧提交受自定义非商业条款约束，商业用途可使用已获授权的独立版本或 Ansys 官方脚本路线。 [参考版本 Workbench MCP README](https://github.com/Cai-aa/CAE-Agent-Hub/blob/09438b7cbf71626d51d5e05b006ac23ede3659ec/MCP/Ansys/Workbench%20MCP/README.md) · [对应提交许可](https://github.com/Cai-aa/CAE-Agent-Hub/blob/09438b7cbf71626d51d5e05b006ac23ede3659ec/LICENSE)

1. 从选定版本的上游仓库克隆或解压，进入 `MCP/Ansys/Workbench MCP`。按该版本 README 创建独立环境。参考版本使用以下命令。
   
   ```powershell
   py -3.12 -m venv .venv
   & .\.venv\Scripts\python.exe -m pip install -e '.[workbench]'
   & .\.venv\Scripts\python.exe -m pip check
   ```
2. 按该版本的 `.env.example` 设置本机 `ANSYS_ROOT`、`WORKBENCH_MCP_ROOT`、`WORKBENCH_MCP_QUEUE_ROOT`、桥接地址和端口。参考版本桥接默认 `127.0.0.1:9885`。按 README 将相应 `workbench_plugin` 中的 ACT 扩展装到匹配版 Mechanical 的用户扩展目录，v251 的目录通常为 `%APPDATA%\Ansys\v251\ACT\extensions`，再在对应 Mechanical 会话加载扩展。
3. 在客户端注册本地 stdio 服务 `ansys-workbench`。启动程序用 MCP 环境的 `.venv\Scripts\python.exe` 绝对路径，唯一启动参数用 `server.py` 绝对路径，工作目录指向 MCP 目录，传入第 2 步环境值。对于 Codex 可以把下例填入当前客户端使用的 `config.toml`，已有同名项时核对其路径后保留或有意更新。
   
   ```toml
   [mcp_servers.ansys-workbench]
   command = 'C:\tools\CAE-Agent-Hub\MCP\Ansys\Workbench MCP\.venv\Scripts\python.exe'
   args = ['C:\tools\CAE-Agent-Hub\MCP\Ansys\Workbench MCP\server.py']
   cwd = 'C:\tools\CAE-Agent-Hub\MCP\Ansys\Workbench MCP'

   [mcp_servers.ansys-workbench.env]
   ANSYS_ROOT = 'C:\Program Files\ANSYS Inc\v251'
   WORKBENCH_MCP_ROOT = 'C:\tools\CAE-Agent-Hub\MCP\Ansys\Workbench MCP'
   WORKBENCH_MCP_QUEUE_ROOT = 'C:\tools\CAE-Agent-Hub\MCP\Ansys\Workbench MCP\workbench_queue'
   WORKBENCH_MCP_HOST = '127.0.0.1'
   WORKBENCH_MCP_PORT = '9885'
   ```
   
   Claude Code 可按上游 README 的 Claude Code 小节，用相同字段注册 stdio MCP。其它客户端按其 MCP 配置界面填同一命令、参数和环境。 [Codex MCP 配置](https://developers.openai.com/codex/mcp) · [Claude Code MCP 配置](https://code.claude.com/docs/en/mcp)
4. 重开客户端，检查服务及实际工具调用。先用 `workbench_detect_tool` 检查安装，再用 `workbench_session_status_tool` 确认当前会话。已打开但未被管理的 Workbench 按其实际 StartServer 端口绑定，或用官方 journal 在独立副本上工作。Mechanical ACT 读项目、实体数和工作目录，确认和预期一致再运行。探测、会话连接、求解和 DesignXplorer 签出各自记录。

## 6. 开始新零件

提交新 CAD 或足够完整的尺寸图，指定载荷、安装界面、材料和应变片信息。在 [案例输入](assets/case-intake.json) 中记录来源及待定项。Skill 先确认真实基准和一个改型点，再进行批量联合优化。有效栅用于信号计算，底基外形用于可装配验收。推荐结果由新鲜 CAD 和真 FEM 决定，交付可打开的工程、优化对照与串扰说明。
