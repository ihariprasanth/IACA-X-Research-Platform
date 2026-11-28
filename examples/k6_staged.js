import http from "k6/http";
import { check } from "k6";
import exec from "k6/execution";

export const options = {
  scenarios: { checkout: { executor:"constant-arrival-rate", rate:30, timeUnit:"1s",
    duration:"20s", preAllocatedVUs:8, maxVUs:24 } },
  thresholds: { dropped_iterations:["count==0"], checks:["rate>0.95"] },
};
const origin = "http://127.0.0.1:8770";
export default function () {
  const id = exec.scenario.iterationInTest;
  if (id % 4 === 0) {
    const read = http.get(origin+"/v1/snapshot");
    check(read, {"background HTTP 200": r => r.status === 200, "background under 180 ms": r => r.timings.duration <= 180});
  } else {
    const result = http.post(origin+"/v1/checkout",JSON.stringify({key:"k6-"+id,quantity:1}),
      {headers:{"Content-Type":"application/json"}});
    check(result, {"checkout HTTP 201":r=>r.status===201,
      "critical under 140 ms":r=>r.timings.duration<=140});
  }
}

