/* Cloudflare Pages middleware checking Cloudflare Access JWT. */
import { tell } from '../../worker/src/access/after.js';
import { verifyPass } from '../../worker/src/access/pass.js';

export async function onRequest(context) {
  const result = await verifyPass(context.request, context.env);
  if (!result.ok) {
    return new Response(result.message, { status: result.status, headers: { 'Content-Type': 'text/plain; charset=utf-8' } });
  }
  tell(context);
  return await context.next();
}
