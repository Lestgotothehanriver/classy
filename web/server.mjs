import express from 'express';
import { createProxyMiddleware } from 'http-proxy-middleware';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
const app = express();
const origin = process.env.CLASSY_API_URL || 'https://api.classystudy.com';
app.disable('x-powered-by');
app.use((req, res, next) => { res.setHeader('X-Content-Type-Options', 'nosniff'); res.setHeader('Referrer-Policy', 'same-origin'); if (req.url.startsWith('/api/')) res.setHeader('Cache-Control', 'no-store'); next(); });
// Mounting /api strips the prefix. The upstream remains fixed and credentials are never logged.
app.use('/api', createProxyMiddleware({target: origin, changeOrigin: true, proxyTimeout: 600000, on: { error: (_err, _req, res) => { if (!res.headersSent) res.writeHead(502, {'Content-Type':'application/json'}); res.end(JSON.stringify({detail:'서버 연결에 실패했습니다. 잠시 후 다시 시도해 주세요.'})); } } }));
const dist = fileURLToPath(new URL('./dist/', import.meta.url));
const policyManifest = JSON.parse(
  readFileSync(dist + 'policies/manifest.json', 'utf8'),
);

const currentPolicyPath = (documentType) => {
  const document = policyManifest.documents?.[documentType];
  const current = document?.versions?.find(
    (version) => version.version === document.currentVersion,
  );
  if (!current?.path?.startsWith('/policies/')) {
    throw new Error(`Invalid current ${documentType} policy manifest entry.`);
  }
  return dist + current.path.slice(1);
};

const currentPrivacyPath = currentPolicyPath('privacy');
const currentServiceTermsPath = currentPolicyPath('service-terms');

app.get('/policies/manifest.json', (_req, res) => {
  res.setHeader('Cache-Control', 'no-cache');
  res.sendFile(dist + 'policies/manifest.json');
});
app.get(['/privacy', '/privacy/'], (_req,res) => res.sendFile(currentPrivacyPath));
app.get(['/service-terms', '/service-terms/'], (_req,res) => res.sendFile(currentServiceTermsPath));
app.get(['/home', '/home/', '/download', '/download/'], (_req, res) =>
  res.sendFile(dist + 'app.html'),
);
// Deep application routes need the empty React shell, not the prerendered
// marketing landing document served at `/`.
app.get(/^\/(?:lectures|instructors|tutoring-posts|messages|notices|my|studio|verification|tutoring|notifications|support)(?:\/.*)?$/, (_req, res) =>
  res.sendFile(dist + 'app.html'),
);
app.use(express.static(dist, {extensions: ['html']}));
app.get('/{*path}', (_req, res) => res.sendFile(dist + 'index.html'));
app.listen(Number(process.env.PORT || 4173), process.env.HOST || '127.0.0.1', () => console.log('Classy Web: http://127.0.0.1:' + (process.env.PORT || 4173)));
