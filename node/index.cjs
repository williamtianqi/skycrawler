const {execFile} = require('node:child_process');
const binary = require('node:path').join(__dirname, 'bin', 'skycrawler');

function invoke(args, body = '') {
  return new Promise((resolve, reject) => {
    const child = execFile(binary, args, {maxBuffer: 128 * 1024 * 1024}, (error, stdout, stderr) => {
      if (error) return reject(new Error(stderr.trim() || error.message));
      try { resolve(JSON.parse(stdout)); } catch (err) { reject(err); }
    });
    child.stdin.on('error', reject);
    child.stdin.end(body);
  });
}

class Crawler {
  constructor({concurrency = 4} = {}) {
    if (!Number.isInteger(concurrency) || concurrency < 1 || concurrency > 16)
      throw new RangeError('concurrency must be an integer between 1 and 16');
    this.concurrency = concurrency;
  }
  fetch(url) { return invoke(['fetch', url]); }
  parse(html, url = 'https://example.invalid/') { return invoke(['parse', url], html); }
  run(source, output) { return invoke(['run', source, output, String(this.concurrency)]); }
}
exports.Crawler = Crawler;
