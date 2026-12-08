const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');

const port = Number(process.env.PORT || 4173);
const page = fs.readFileSync(path.join(__dirname, 'public', 'index.html'));

http
  .createServer((request, response) => {
    if (request.url === '/' || request.url === '/index.html') {
      response.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
      response.end(page);
      return;
    }
    response.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' });
    response.end('not found');
  })
  .listen(port, '127.0.0.1', () => {
    console.log(`Smoke server em http://127.0.0.1:${port}`);
  });
