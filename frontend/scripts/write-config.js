import fs from 'fs';
import path from 'path';

const publicDir = path.resolve(process.cwd(), 'public');
if (!fs.existsSync(publicDir)) fs.mkdirSync(publicDir, { recursive: true });

const apiBase = process.env.VITE_API_BASE || 'http://localhost:8000';
const out = { apiBase };
fs.writeFileSync(path.join(publicDir, 'config.json'), JSON.stringify(out, null, 2));
console.log('Wrote public/config.json ->', apiBase);
