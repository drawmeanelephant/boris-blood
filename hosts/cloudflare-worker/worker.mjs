import wasmModule from "./boris-embed-small.wasm";
import { instantiate } from "./abi.mjs";
import { handleRequest } from "./handler.mjs";

const boris = await instantiate(wasmModule);

export default {
  async fetch(request, env) {
    return handleRequest(request, env, {
      instantiateFrom: () => Promise.resolve(boris),
    });
  },
};
