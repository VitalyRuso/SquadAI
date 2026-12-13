export default {
  fetch(request, env) {
    // Service bindings avoid the public workers.dev network route.
    return env.SQUADAI.fetch(request);
  },
};
