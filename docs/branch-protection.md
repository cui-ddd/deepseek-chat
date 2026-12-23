# main 分支保护配置说明

远程仓库：`https://github.com/cui-ddd/deepseek-chat`（私有）

## 为什么要手动配

GitHub 的**分支保护规则（Branch Protection Rules）在私有仓库上属于付费功能**，需要 GitHub Pro 订阅。仓库保持私有的情况下，通过 API 或网页都无法启用：

```
$ gh api -X PUT repos/cui-ddd/deepseek-chat/branches/main/protection ...
{"message":"Upgrade to GitHub Pro or make this repository public to enable this feature."}
```

两个可选路径：

1. **保持私有 + 升级 GitHub Pro**：订阅后在网页配置。
2. **改为公开仓库**：立即可用，但仓库内所有内容（代码、文档、提交历史）对全网可见。

考虑到仓库内含真实姓名与班级信息，本方案建议**保持私有**，按下面步骤配置；如考试要求必须启用，可接受公开代价再执行。

## 网页配置步骤

1. 打开 `https://github.com/cui-ddd/deepseek-chat/settings/branches`
2. 点击 **Add branch protection rule**
3. **Branch name pattern** 填 `main`
4. 勾选以下选项：

| 选项 | 值 | 作用 |
|------|-----|------|
| Require a pull request before merging | ✅ 勾选 | 禁止直接 push，必须走 PR |
| Require approvals | 1（可设 0） | PR 需审批 |
| Dismiss stale pull request approvals when new commits are pushed | ✅ | 新提交后旧批准失效 |
| Require status checks to pass before merging | 视需要 | 如配置 CI 则勾选 |
| **Do not allow bypassing the above settings** | ✅ 勾选 | 管理员也不能绕过 |
| **Allow force pushes** | ❌ 不勾 | 禁止强推 |
| **Allow deletions** | ❌ 不勾 | 禁止删除分支 |

5. 点击 **Create** 保存。

## 命令行配置（GitHub Pro 可用时）

```bash
gh api -X PUT repos/cui-ddd/deepseek-chat/branches/main/protection \
  -F required_status_checks=null \
  -F enforce_admins=true \
  -F required_pull_request_reviews='{"dismiss_stale_reviews":true,"required_approving_review_count":1}' \
  -F restrictions=null \
  -F allow_force_pushes=false \
  -F allow_deletions=false
```

关键三项与评分要求的对应：

| 评分要求 | 对应配置 |
|----------|----------|
| 不允许删除 | `allow_deletions=false` |
| 不允许推送 | `required_pull_request_reviews` 已启用 |
| 合并要提交 PR | `require_pr=true`（PR 是唯一入口） |

## 验证是否生效

配置完成后，在本地尝试直接推送 main，应当被拒绝：

```bash
git checkout main
git commit --allow-empty -m "test"
git push origin main
# 预期：remote: error: GH006: Protected branch update failed
```

再验证 PR 路径仍然可用：从 dev 推送 → 开 PR → 合并，应当成功。

## 当前状态

- 远程 `main` 与 `dev` 分支均已推送
- PR #1（dev → main）已合并
- 分支保护规则：**待手动配置**（受私有仓库付费限制）
