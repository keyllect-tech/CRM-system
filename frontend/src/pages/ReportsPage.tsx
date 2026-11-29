import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card, CardContent } from "../components/ui/card";
import { getSalesReport } from "../lib/api";

function errorText(error: unknown) {
  return error instanceof Error ? error.message : "Не удалось загрузить отчёт.";
}

export function ReportsPage() {
  const report = useQuery({ queryKey: ["sales-report"], queryFn: getSalesReport });
  const data = report.data;
  const chartData = (data?.payments ?? []).map((item) => ({
    day: new Date(`${item.date}T00:00:00`).toLocaleDateString("ru-RU", { day: "2-digit", month: "2-digit" }),
    amount: Number(item.amount),
    currency: item.currency,
  }));
  const totalOrders = (data?.orders ?? []).reduce((total, item) => total + item.count, 0);
  const totalPayments = (data?.payments ?? []).reduce<Record<string, number>>((totals, item) => {
    totals[item.currency] = (totals[item.currency] ?? 0) + Number(item.amount);
    return totals;
  }, {});
  return (
    <div className="space-y-6">
      <div><h2 className="text-2xl font-semibold tracking-tight">Отчёты</h2><p className="mt-1.5 text-sm text-muted-foreground">Фактические продажи и поступившие оплаты за последние 30 дней.</p></div>
      {report.isError && <div role="alert" className="rounded-lg border border-destructive/30 bg-destructive/5 px-4 py-3 text-sm text-destructive">{errorText(report.error)}</div>}
      <div className="grid gap-4 sm:grid-cols-2"><Card><CardContent className="p-5"><p className="text-sm text-muted-foreground">Заказов за период</p><p className="mt-3 text-3xl font-semibold">{report.isPending ? "…" : totalOrders.toLocaleString("ru-RU")}</p></CardContent></Card><Card><CardContent className="p-5"><p className="text-sm text-muted-foreground">Полученные оплаты</p><p className="mt-3 text-xl font-semibold">{report.isPending ? "…" : Object.entries(totalPayments).map(([currency, amount]) => `${amount.toLocaleString("ru-RU")} ${currency}`).join(" · ") || "0 UZS"}</p></CardContent></Card></div>
      <Card><CardContent className="p-5"><h3 className="font-semibold">Оплаты по дням</h3><p className="mt-1 text-xs text-muted-foreground">Суммы разных валют отображаются отдельными сериями.</p>
        {report.isPending ? <div className="grid h-[300px] place-items-center text-sm text-muted-foreground">Загружаем отчёт...</div>
          : !data?.payments.length ? <div className="grid h-[300px] place-items-center text-sm text-muted-foreground">Оплат за период нет.</div>
            : <div className="mt-5 h-[320px]"><ResponsiveContainer width="100%" height="100%"><BarChart data={chartData}><CartesianGrid stroke="currentColor" strokeDasharray="4 5" vertical={false} className="chart-grid" /><XAxis dataKey="day" axisLine={false} tickLine={false} tick={{ fill: "currentColor", fontSize: 11 }} /><YAxis axisLine={false} tickLine={false} tick={{ fill: "currentColor", fontSize: 11 }} /><Tooltip formatter={(value, _name, item) => [`${Number(value).toLocaleString("ru-RU")} ${item.payload.currency}`, "Оплаты"]} contentStyle={{ borderRadius: 10, border: "1px solid hsl(var(--border))", background: "hsl(var(--card))", color: "hsl(var(--foreground))", fontSize: 12 }} /><Bar dataKey="amount" fill="#6366f1" radius={[4, 4, 0, 0]} /></BarChart></ResponsiveContainer></div>}
      </CardContent></Card>
      {data && <Card><CardContent className="p-0"><div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead className="border-b border-border bg-muted/40 text-xs text-muted-foreground"><tr><th className="px-5 py-3 font-medium">Дата</th><th className="px-5 py-3 font-medium">Валюта</th><th className="px-5 py-3 font-medium">Заказы</th><th className="px-5 py-3 font-medium">Оплаты</th></tr></thead><tbody className="divide-y divide-border">{Array.from(new Set([...data.orders.map((item) => `${item.date}:${item.currency}`), ...data.payments.map((item) => `${item.date}:${item.currency}`)])).sort().reverse().map((key) => { const [date, currency] = key.split(":"); const count = data.orders.find((item) => item.date === date && item.currency === currency)?.count ?? 0; const paid = data.payments.find((item) => item.date === date && item.currency === currency)?.amount ?? "0"; return <tr key={key}><td className="px-5 py-3.5">{new Date(`${date}T00:00:00`).toLocaleDateString("ru-RU")}</td><td className="px-5 py-3.5">{currency}</td><td className="px-5 py-3.5">{count}</td><td className="px-5 py-3.5">{Number(paid).toLocaleString("ru-RU")}</td></tr>; })}</tbody></table></div></CardContent></Card>}
    </div>
  );
}
