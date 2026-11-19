// Preloaded into LoopTroop (NODE_OPTIONS=--require ...). Node's built-in fetch gives up after 300 s without response
// headers. OpenCode's prompt call only answers when the model is done, and local models queued behind model swaps can
// take longer than that. Timeouts stay enforced by LoopTroop's own per-phase deadlines.
const { Agent, setGlobalDispatcher } = require(process.env.HOME + "/factory/bin/looptroop/node_modules/undici");
setGlobalDispatcher(new Agent({ headersTimeout: 0, bodyTimeout: 0, connectTimeout: 30_000 }));
