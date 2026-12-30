# 更新日志

## 2026-12-30（性能优化）

- OCR 优先使用 DirectML 显卡推理（与 MAA 相同思路：ONNX Runtime + DirectML），不可用时自动回退 CPU
- CPU 回退模式限制 ONNX Runtime 线程数（最多 4）并限制 OpenCV 内部线程，降低 CPU 占用
- 新增 `OCR_DEVICE` / `OCR_CPU_THREADS` / `CV2_THREADS` 环境变量；Windows 依赖改为 `onnxruntime-directml`
- README 补充 Windows 显卡加速安装说明与启动日志说明

## 2026-12-30

- 建立标准 GitHub 仓库结构：`src/` 核心脚本、`tools/` 分析工具、`data/` 数据库与导出表、`docs/` 说明与参考图
- 主脚本重命名为 `唐诗集句.py`，支持无参数运行（默认持续集句直到诗库抽空/触发保护）
- 修复 OCR 一字误差导致候选未对齐已收集诗句/效果/诗人优先级失效的问题
- 支持 8 字短句（如「鹅鹅鹅曲项向天歌」）正常识别参与决策
- 修复结果页 OCR 多字/漏字生成重复诗句的问题
- 修复付费更换计数与灵犀扣减、被拒绝更换计数不准确的问题
- 清理过期校准标记，`STOP_DANGER` 前保存数据库
- 合并 3 组 OCR 形近重复句（125 → 122 条），补全诗人表并迁移 `type_overrides`
- 支持通过 `MUMU_HOME` / `MUMU_ADB` / `MUMU_RENDER_DLL` / `MUMU_SERIAL` 环境变量配置模拟器路径
- 整理并导出诗句总表、韵脚转韵表、押韵组表、效果类别表 4 张 CSV
