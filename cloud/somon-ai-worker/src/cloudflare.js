import {DurableObject} from "cloudflare:workers";
import {QuotaLedger} from "./limits.js";

export {default} from "./index.js";

export class QuotaCoordinator extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.ledger = new QuotaLedger(ctx, env);
  }

  check(payload) {
    return this.ledger.check(payload);
  }
}
