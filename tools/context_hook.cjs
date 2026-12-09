const { appendFileSync } = require('node:fs');
const { relative, sep } = require('node:path');

let input = '';
process.stdin.on('data', chunk => { input += chunk; });
process.stdin.on('end', () => {
  const event = JSON.parse(input);
  const file = relative(process.argv[3], event.file_path);
  if (file === '..' || file.startsWith(`..${sep}`)) return;
  const trigger = event.trigger_file_path && relative(process.argv[3], event.trigger_file_path);
  appendFileSync(process.argv[2], JSON.stringify({
    file: file.split(sep).join('/'),
    reason: event.load_reason,
    ...(trigger ? { trigger: trigger.split(sep).join('/') } : {}),
  }) + '\n');
});
