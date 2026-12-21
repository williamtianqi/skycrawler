const platform = process.platform + '-' + process.arch;
if (!['darwin-arm64','linux-arm64','linux-x64'].includes(platform))
  throw new Error('Unsupported SkyCrawler platform: ' + platform);
module.exports = require('node:path').join(__dirname,'bin','skycrawler-' + platform);
