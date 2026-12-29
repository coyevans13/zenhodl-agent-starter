/**
 * Local x402 v2 bridge. ESM, Node 24+, Python 3.10+ on macOS/Linux.
 * Save the reviewed buyer.py next to this file. Importing never starts a payment.
 * Use only inside an approved wallet policy with one fixed folder per payer.
 * Never log or expose signed headers, tokens or wallet credentials to a model.
 * Recovery: use buyer.py SKU --retry with the same state, never sign again.
 */
import { spawn } from "node:child_process";
import { once } from "node:events";
import { createInterface } from "node:readline";
import { fileURLToPath } from "node:url";

export type Approval = { sku: string; payer: string; exactUSDC: string; folder?: string };
export type Delivery = { file: string; receipt: string; sha256: string };
type WalletRequest<T> = { challenge: T; idempotency_key: string };
const stopped = "Order stopped. Check the private order state and wallet before recovery. Do not sign again.";

// authorize must only return the PAYMENT-SIGNATURE header value, never fetch or settle.
// For an eligible low-level wallet API, pass the original challenge and reuse
// idempotency_key. Refuse any wallet that can only fetch or resend purchases.
export async function purchase<T>(
  approval: Approval,
  authorize: (request: WalletRequest<T>) => Promise<string>,
): Promise<Delivery> {
  const { sku, payer, exactUSDC, folder } = approval;
  if (!/^[a-z0-9_]{1,80}$/.test(sku) || !/^0x[0-9a-fA-F]{40}$/.test(payer) ||
      !/^[0-9]{1,8}(?:[.][0-9]{1,6})?$/.test(exactUSDC) ||
      (folder !== undefined && !folder.startsWith("/"))) throw new Error("Invalid approval");
  const buyer = fileURLToPath(new URL("./buyer.py", import.meta.url));
  const args = ["-I", buyer, sku, "--pay-usdc", exactUSDC, "--wallet-stdio", payer];
  if (folder) args.push("--folder", folder);
  // No wallet environment or bearer secrets passed to Python.
  const proc = spawn("python3", args, {
    env: { PATH: process.env.PATH, HOME: process.env.HOME },
    stdio: ["pipe", "pipe", "ignore"],
  });
  proc.stdin.on("error", () => proc.kill());
  const done = once(proc, "close").then(([status]) => status, () => -1);
  const lines = createInterface({ input: proc.stdout, crlfDelay: Infinity });
  let authorized = false;
  let result = "";
  try {
    for await (const line of lines) {
      if (authorized) {
        result += line;
        continue;
      }
      const request = JSON.parse(line) as WalletRequest<T>;
      if (!request.challenge || !request.idempotency_key) throw new Error(stopped);
      authorized = true;
      const header = await authorize(request);
      if (!/^[a-zA-Z0-9+/]+={0,2}$/.test(header) || header.length > 65536) throw new Error(stopped);
      proc.stdin.end(header + "\n");
    }
    if ((await done) !== 0 || !authorized) throw new Error(stopped);
    const { file, receipt, sha256 } = JSON.parse(result);
    if (!file || !receipt || !/^[a-f0-9]{64}$/.test(sha256)) throw new Error(stopped);
    return { file, receipt, sha256 };
  } catch {
    proc.kill();
    throw new Error(stopped);
  }
}

const encode = (payload: unknown) => Buffer.from(JSON.stringify(payload)).toString("base64");

// Coinbase CDP SDK account that supports signX402Payment. No wallet provisioning.
export function buyWithCoinbase<T>(
  approval: Approval,
  account: { address: string; signX402Payment: (challenge: T, index: number) => Promise<unknown> },
) {
  if (account.address.toLowerCase() !== approval.payer.toLowerCase()) throw new Error("Wrong wallet");
  return purchase<T>(approval, async ({ challenge }) => encode(await account.signX402Payment(challenge, 0)));
}

// Standard @x402/core client configured by the owner for exact Base USDC.
export function buyWithClient<T>(
  approval: Approval,
  client: { createPaymentPayload: (challenge: T) => Promise<unknown> },
) {
  return purchase<T>(approval, async ({ challenge }) => encode(await client.createPaymentPayload(challenge)));
}
