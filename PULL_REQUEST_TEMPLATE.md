## 变更摘要（中文，必填）

<!--
请用 2-5 句自然、清晰的中文手写说明：
1. 这次到底改了什么？
2. 为什么要这样改？
3. 影响了哪些模块、接口或部署配置？
4. 本地怎么验证的？
（严禁直接粘贴 git log 或英文模板套话）
-->

---

## Linked Issue

- Closes #

## Change Type (Single Responsibility)

- [ ] Code (`feat` / `fix` / `refactor`)
- [ ] Docker / CI (`docker` / `ci`)
- [ ] Documentation only (`docs` — must NOT mix with functional code changes)

## Architecture & Decoupling Checklist

- [ ] **文档与代码已分离**：本 PR 未将大段文档修改与业务代码混在一起提交
- [ ] **解耦边界清晰**：无跨仓库源码耦合、无硬编码本机路径/密钥、前后端严格走 `/api/*`
- [ ] **Docker 优先**：涉及运行环境/依赖/端口变更时已同步更新 `Dockerfile` / `docker-compose.yml` / `.env.example`

## Verification

- [ ] Frontend build passed (`npm run build`, if applicable)
- [ ] Offline tests passed (`pytest`, zero paid API calls, if applicable)
- [ ] Docker config/build verified (`docker compose config -q` / `docker compose build`, if applicable)

```text
Paste exact verification commands and pass/fail summary here.
```

## Notes / Rollback

- Any breaking changes, env var additions, or rollback considerations.
