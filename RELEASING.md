# Releasing Histeeria SDK

> **First release?** Complete the [one-time setup](#one-time-setup-required-before-the-first-release) below (~5 minutes), then re-run the workflow: [Actions → Release → Run workflow](https://github.com/histeeria/histeeria-sdk/actions/workflows/release.yml) with tag `v0.1.0`.

Both packages publish automatically when you push a semver tag:

```bash
git tag v0.1.0
git push origin v0.1.0
```

The [Release workflow](.github/workflows/release.yml) publishes:

| Package    | Registry | Install command        |
| ---------- | -------- | ---------------------- |
| `histeeria` (Python)     | PyPI | `pip install histeeria` |
| `histeeria` (TypeScript) | npm  | `npm install histeeria` |

## One-time setup (required before the first release)

### 1. PyPI — Trusted Publishing (recommended)

1. Sign in at [pypi.org](https://pypi.org) (create an account if needed).
2. Go to **Account settings → Publishing → Add a new pending publisher**.
3. Configure:
   - **PyPI Project Name:** `histeeria`
   - **Owner:** `histeeria`
   - **Repository name:** `histeeria-sdk`
   - **Workflow name:** `release.yml`
   - **Environment name:** `pypi`
4. Save. No API token is stored in GitHub — PyPI trusts the OIDC token from Actions.

### 2. npm — Automation token

1. Sign in at [npmjs.com](https://www.npmjs.com) (org/user must own the `histeeria` name).
2. **Access Tokens → Generate New Token → Granular Access Token**
   - Packages: read/write for `histeeria`
   - Or use **Automation** token for CI
3. In GitHub: **histeeria/histeeria-sdk → Settings → Secrets and variables → Actions**
   - Create environment **`npm`**
   - Add secret **`NPM_TOKEN`** with the token value

### 3. GitHub Environments

Create two environments under **Settings → Environments**:

- **`pypi`** — used by the Python publish job (Trusted Publishing; no secret required)
- **`npm`** — holds `NPM_TOKEN`

Optional: enable **Required reviewers** on `npm` if you want manual approval before each npm publish.

## Bumping a version

Keep versions in sync:

1. `python/histeeria/version.py` → `__version__`
2. `python/pyproject.toml` → `[project] version` (or rely on hatch `tool.hatch.version.path`)
3. `typescript/package.json` → `"version"`
4. `typescript/src/index.ts` → `VERSION` constant

Then tag and push:

```bash
git commit -am "chore: release v0.1.1"
git tag v0.1.1
git push origin main --tags
```

## Verify after release

```bash
pip install histeeria==0.1.0
python -c "from histeeria import Histeeria, __version__; print(__version__)"

npm install histeeria@0.1.0
node -e "import('histeeria').then(m => console.log(m.VERSION))"
```

## Manual publish (fallback)

```bash
# Python
cd python && python -m pip install build && python -m build
python -m twine upload dist/*   # needs TWINE_USERNAME=__token__ TWINE_PASSWORD=pypi-...

# TypeScript
cd typescript && npm ci && npm test && npm run build && npm publish --access public
```
