# 本机环境与 CAD 驱动

## 发现与分层验证

1. 从 PowerShell 运行 `& ./scripts/Test-TorqueEnvironment.ps1`。检查 SOLIDWORKS、`RunWB2.exe`、`ansys-mechanical.exe`、`ANSYS<revision>.exe`、ACT 文件和运行的相关进程。脚本只报安装与进程。
2. 有 `ansys-workbench` MCP 时，先运行 `workbench_detect_tool`，再用 `workbench_session_status_tool` 查询会话，绑定后用 `workbench_project_inventory_tool` 读当前工程和系统。已有 Workbench 但未受管时，按经证实的 StartServer 端口绑定，或保留活动工程并对独立副本使用原生 journal/Mechanical。已有文件队列或 ACT 时用 `mechanical_probe_session_tool` 或等效只读脚本打印所在工程、模型体数和工作目录。以当前 JSON 及目标副本核对。独立求解、外部 DX Custom DOE 和原生 CAD 参数刷新分别实测。能发现 MCP、端口或 ACT 文件只证明对应层可用。
3. 当前已验证 Windows 路径从 SOLIDWORKS 2024（版本 32）与 Ansys 2025 R1（v251）起步。未来项目优先使用其已保存版本兼容的本机安装。某些 MCP 工具默认 261，使用 2025 R1 时传 251。优先使用 Ansys 官方 Workbench journal、Mechanical Python/ACT 或 PyMechanical 作为备用控制路径。端口、会话和 DLL 以实机为准。 [PyMechanical 运行方式](https://mechanical.docs.pyansys.com/version/stable/getting_started/running_mechanical.html)
4. 新机器安装：先用厂商安装介质配置已授权的 SOLIDWORKS、Workbench/Mechanical、所需 CAD 接口和可用许可证。在 Workbench CAD Configuration Manager 核对对应 SOLIDWORKS 接口。DX 使用独立的原生 RSO 副本试运行签出。无该许可证或回读失败时，本地 Python 拟合与搜索，真有限元仍使用 Ansys。
5. 数值脚本在独立 Python 环境安装 `numpy`。只有本地矩形盒 NSGA-II 分支需要 `pymoo`。保存 Python、NumPy 和 pymoo 版本。不要升级 CASE 的运行环境或替换 ACT Python 来安装数据分析库。

## 安装或恢复 Workbench MCP

新机器按[部署说明的 MCP 小节](../DEPLOYMENT.md#5-可选安装-workbench-mcp) 安装第三方服务与 ACT 扩展。已有配置时先用只读工具回读。遇到 Python 下载失败时检查解释器、网络、默认索引和证书，按接收方环境选择可信索引。

## 隔离与来源

- 将批次放进唯一目录。保留 `CAD/`、`Workbench/`、`results/`、`plots/`、`logs/` 和每点求解文件。旧版 journal 遇到中文或多层路径转义时，在 ASCII 工作目录保存副本及回写证据。正式记录仍保留源的真实路径。
- 对活动原件读取文件路径、配置、单位、尺寸、特征与保存标记。若需采用未保存版本，先将其另存为会话快照并核验活动文档和源哈希，然后只在快照派生的副本操作。若当前工作方式无法确认会话来源，明确使用已验证的磁盘版或等待用户决定。存在外部依赖时复制引用树或建立可追溯的 Pack and Go。
- Workbench 几何系统刷新前，核对 `GetProjectFile()`、目标 Geometry/Model 系统、实际几何源、工作目录及文件列表均指向本批副本。中性格式每点重新导出，并核对坐标、单位和 Mechanical 实测。面 ID 变化属于正常情况，按本件规则重新定位。
- 先用一项小扰动验证原生 Parameter Set 输入可写及 CAD→Mechanical 新几何。直接驱动模型通常启用 CAD 关联与参数过滤。失败时使用 SOLIDWORKS COM 重建副本并重新导入 Parasolid/STEP。每个几何只由自己的配置、输入和有效拓扑决定。

## CAD 适配与现成的长度驱动入口

建立变量映射表，每项记录请求值、独立驱动名、特征、配置、单位、改动方向和实测定义。固定用户锁定的外径、孔系/沉孔、包络、配合面、螺栓台阶等。梁顶贴片时优先从梁底驱动轴向厚度。跨距由实际根部定义，确认内外两个圆角独立。先测试单独 b、t、L、ri 的小改动，确认其它变量和保护界面在公差内。用所有梁的面及边界建立额外 CAD 验收，检查最小三维壁厚、干涉和完整可贴面。中性 CAD 无历史时用可审查的再参数化分支，尺寸表设计需包括完整孔系、配合、根部和包络。更换拓扑时重建变量和意义。

已有可写尺寸的单体 SLDPRT 可在 Windows PowerShell 5.1 使用通用拷贝写入器：

```powershell
powershell.exe -NoProfile -STA -File scripts/Update-SolidWorksPart.ps1 -Source C:\model\source.SLDPRT -OutputDirectory C:\cases\copy_batch -Tag TRY01 -Configuration Default -DimensionsJson C:\cases\TRY01_dimensions.json
```

尺寸 JSON 是对象，键是当前配置的完整尺寸名，如 `{"D1@Sketch17": 7.4}`，值为 mm。脚本要求已运行 SOLIDWORKS，来源为已保存且自包含的零件，输出目录和点号由调用者指定。它核验读取路径、配置、写入码、重建、实体数、保存后的参数回读和中性文件；调用者另验真实几何与接口。活动快照、方程及扫描/放样/草图重建等交给 CAD 专用适配器。官方长度 API 按 m 传值。 [SOLIDWORKS SetSystemValue3](https://help.solidworks.com/2024/English/api/sldworksapi/SolidWorks.interop.sldworks~SolidWorks.interop.sldworks.IDimension~SetSystemValue3.html)

若本机允许按进程运行已审查的脚本，但 Windows PowerShell 默认策略限制 `-File`，可在上述一次调用上显式指定进程级 `-ExecutionPolicy Bypass`。保留机器与用户级设置。
