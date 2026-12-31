// ঐচ্ছিক ফ্রি Cloudflare Worker: Telegram Approve/Reject বাটনে চাপার ০.৫ সেকেন্ডেই GitHub Issue লেবেল দেয়!
// Environment Variables (Cloudflare Worker Settings -> Variables & Secrets):
//   TG_BOT_TOKEN    : Telegram Bot Token (@BotFather থেকে)
//   TG_CHAT_ID      : আপনার নিজের Telegram Chat ID
//   GH_TOKEN        : Fine-grained GitHub Token (news-card-bot -> Issues: R/W)
//   GH_REPO         : your-username/your-news-bot
//   WEBHOOK_SECRET  : যেকোনো গোপন শব্দ (setWebhook এর secret_token হিসেবে দেবেন)

export default {
  async fetch(request, env) {
    if (request.method !== "POST") return new Response("OK");
    if (env.WEBHOOK_SECRET && request.headers.get("X-Telegram-Bot-Api-Secret-Token") !== env.WEBHOOK_SECRET) {
      return new Response("Forbidden", { status: 403 });
    }
    const update = await request.json().catch(() => null);
    const cb = update?.callback_query;
    if (!cb) return new Response("OK");

    const chatId = String(cb.message?.chat?.id || "");
    if (chatId !== String(env.TG_CHAT_ID)) return new Response("OK");

    const [action, num] = String(cb.data || "").split(":");
    if (!["approve", "reject"].includes(action) || !/^\d+$/.test(num || "")) return new Response("OK");

    const ghHeaders = {
      "Authorization": `Bearer ${env.GH_TOKEN}`,
      "Accept": "application/vnd.github+json",
      "User-Agent": "NewsCardStudioTelegramWorker",
      "Content-Type": "application/json",
    };

    await fetch(`https://api.github.com/repos/${env.GH_REPO}/issues/${num}/labels`, {
      method: "POST", headers: ghHeaders, body: JSON.stringify({ labels: [action] }),
    });
    if (action === "reject") {
      await fetch(`https://api.github.com/repos/${env.GH_REPO}/issues/${num}`, {
        method: "PATCH", headers: ghHeaders, body: JSON.stringify({ state: "closed" }),
      });
    }

    const note = action === "approve" ? `✅ #${num} অনুমোদন হয়েছে — ১ মিনিটে পেজে পোস্ট হবে!` : `❌ #${num} বাতিল করা হয়েছে।`;
    await fetch(`https://api.telegram.org/bot${env.TG_BOT_TOKEN}/answerCallbackQuery`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ callback_query_id: cb.id, text: note }),
    });
    await fetch(`https://api.telegram.org/bot${env.TG_BOT_TOKEN}/editMessageReplyMarkup`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ chat_id: chatId, message_id: cb.message.message_id, reply_markup: { inline_keyboard: [] } }),
    });
    await fetch(`https://api.telegram.org/bot${env.TG_BOT_TOKEN}/sendMessage`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ chat_id: chatId, text: note, reply_to_message_id: cb.message.message_id }),
    });
    return new Response("OK");
  }
};
