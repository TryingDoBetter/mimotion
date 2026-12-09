# 个人部署配置

- 每天北京时间 15:00（UTC 07:00）由 `.github/workflows/run.yml` 触发；GitHub 调度可能延迟。
- 每次直接使用 CONFIG 的 MIN_STEP、MAX_STEP，不按执行时刻折算；日常配置为 8001～8997。
- CONFIG、AES_KEY 保存于仓库 Actions Secrets。勿把账号密码放进代码、Issue 或日志。
- GitHub 自动提供的 GITHUB_TOKEN 仅在本仓库任务中使用，工作流声明 contents: write 以保存加密登录缓存；无需 PAT、CRON_HOURS 或第三方通知服务。
- 已移除随机修改执行时间的 cron.yml。不要直接用上游覆盖此定制，否则时间和步数行为会改变。
- 首次使用可临时将 CONFIG 的上下限都设为 100，手动运行后检查微信显示；验证结束必须恢复 8001、8997。
- API 返回成功与微信实际同步是两个独立检查。未绑定手环的账号尤其需确认手机端实际结果。
- 公开仓库长期无活动时 GitHub 可能停止定时任务；接口失效或账号密码改变也需维护。

离线验证：`python -m unittest discover -s tests -v`。测试不使用真实账号或网络。

本仓库代码基于上游 df9986904023bf2fb9edcffd26e7714bd04befb4。
