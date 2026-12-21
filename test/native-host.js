// 模擬 Chrome Native Messaging 呼叫本機轉檔元件：node test/native-host.js <檔案> <輸出.pdf>
const { spawn } = require('child_process');
const fs = require('fs');
const path = require('path');
const [, , input, output] = process.argv;
const bat = path.join(__dirname, '..', 'extension', 'native', 'gw-convert-host.bat');
const p = spawn('cmd.exe', ['/c', bat], { stdio: ['pipe', 'pipe', 'inherit'] });
const msg = Buffer.from(JSON.stringify({ type: 'convert', ext: path.extname(input), data: fs.readFileSync(input).toString('base64') }));
const len = Buffer.alloc(4); len.writeUInt32LE(msg.length);
p.stdin.write(Buffer.concat([len, msg])); p.stdin.end();
let buf = Buffer.alloc(0); const parts = [];
p.stdout.on('data', (d) => {
  buf = Buffer.concat([buf, d]);
  while (buf.length >= 4) {
    const n = buf.readUInt32LE(0);
    if (buf.length < 4 + n) break;
    const m = JSON.parse(buf.slice(4, 4 + n).toString('utf8')); buf = buf.slice(4 + n);
    if (m.type === 'chunk') { parts[m.i] = m.data; console.log('chunk', m.i + 1, '/', m.n, m.data.length); }
    else console.log(m.type, JSON.stringify(m).slice(0, 200));
    if (m.type === 'done') { fs.writeFileSync(output, Buffer.from(parts.join(''), 'base64')); console.log('寫入', output, fs.statSync(output).size); }
  }
});
p.on('exit', (c) => console.log('host exit', c));
