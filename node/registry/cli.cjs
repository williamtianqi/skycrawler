#!/usr/bin/env node
const result = require('node:child_process').spawnSync(require('../native.cjs'),process.argv.slice(2),{stdio:'inherit'});
if (result.error) throw result.error;
process.exitCode = result.status ?? 1;
