import { handleRequest, handleSchedule } from "./refresh.js";

export default {
  fetch(request, env) {
    return handleRequest(request, env);
  },
  scheduled(event, env) {
    return handleSchedule(env, new Date(event.scheduledTime));
  },
};
