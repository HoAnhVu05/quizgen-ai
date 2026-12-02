const { execSync } = require('child_process');
const fs = require('fs');
const path = require('path');

try {
  const root = path.resolve(__dirname, '..');
  if (fs.existsSync(path.join(root, '.git')) && fs.existsSync(path.join(root, '.githooks', 'pre-commit'))) {
    execSync('git config core.hooksPath .githooks', { cwd: root, stdio: 'ignore' });
    console.log('[QuizGen] Configured git core.hooksPath -> .githooks');
  }
} catch {
  // Ignore in CI / non-git archives
}
