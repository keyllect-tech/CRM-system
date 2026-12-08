import { useMemo, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CreditCard, Plus, ShoppingCart, X } from "lucide-react";
import { toast } from "sonner";
import { Button } from "../components/ui/button";
import { Card, CardContent } from "../components/ui/card";
import {
  createOrder,
  createOrderPayment,
  getAllCustomers,
  getOrders,
  getAllProducts,
  updateWebsiteOrder,
  type BusinessRole,
  type Order,
  type OrderInput,
} from "../lib/api";

type SaleLine = { product: string; quantity: string };
const emptyLine: SaleLine = { product: "", quantity: "1" };

function errorText(error: unknown) {
  return error instanceof Error ? error.message : "Не удалось выполнить операцию.";
}

function money(value: string | number, currency: string) {
  return `${Number(value).toLocaleString("ru-RU", { maximumFractionDigits: 2 })} ${currency}`;
}

export function SalesPage({ role }: { role: BusinessRole }) {
  const [saleOpen, setSaleOpen] = useState(false);
  const [paymentOrder, setPaymentOrder] = useState<Order | null>(null);
  const [saleKey, setSaleKey] = useState("");
  const [paymentKey, setPaymentKey] = useState("");
  const [page, setPage] = useState(1);
  const [lines, setLines] = useState<SaleLine[]>([{ ...emptyLine }]);
  const [customer, setCustomer] = useState("");
  const [currency, setCurrency] = useState<"UZS" | "USD">("UZS");
  const [discount, setDiscount] = useState("0.00");
  const [initialPayment, setInitialPayment] = useState("");
  const [paymentMethod, setPaymentMethod] = useState<"cash" | "card" | "bank_transfer" | "other">("cash");
  const [notes, setNotes] = useState("");
  const [paymentAmount, setPaymentAmount] = useState("");
  const [extraPaymentMethod, setExtraPaymentMethod] = useState<"cash" | "card" | "bank_transfer" | "other">("cash");
  const queryClient = useQueryClient();
  const orders = useQuery({ queryKey: ["orders", page], queryFn: () => getOrders(page) });
  const products = useQuery({ queryKey: ["products", "sale"], queryFn: () => getAllProducts() });
  const customers = useQuery({ queryKey: ["customers", "sale"], queryFn: () => getAllCustomers() });
  const invalidate = async () => Promise.all([
    queryClient.invalidateQueries({ queryKey: ["orders"] }),
    queryClient.invalidateQueries({ queryKey: ["products"] }),
    queryClient.invalidateQueries({ queryKey: ["stock-movements"] }),
    queryClient.invalidateQueries({ queryKey: ["financial-transactions"] }),
    queryClient.invalidateQueries({ queryKey: ["dashboard"] }),
  ]);
  const saleMutation = useMutation({
    mutationFn: ({ input, key }: { input: OrderInput; key: string }) => createOrder(input, key),
    onSuccess: async () => {
      await invalidate();
      toast.success("Продажа оформлена, остатки списаны");
      setSaleOpen(false);
      resetForm();
      setSaleKey("");
    },
  });
  const paymentMutation = useMutation({
    mutationFn: ({ orderId, amount, method, key }: { orderId: number; amount: string; method: "cash" | "card" | "bank_transfer" | "other"; key: string }) =>
      createOrderPayment(orderId, { amount, method }, key),
    onSuccess: async () => {
      await invalidate();
      toast.success("Оплата зарегистрирована");
      setPaymentOrder(null);
      setPaymentAmount("");
      setPaymentKey("");
    },
  });
  const websiteMutation = useMutation({
    mutationFn: ({ orderId, action }: { orderId: number; action: "fulfill" | "cancel" }) =>
      updateWebsiteOrder(orderId, action),
    onSuccess: async (order) => {
      await invalidate();
      toast.success(order.status === "fulfilled" ? "Заказ проведён, остаток обновлён" : "Заказ отменён");
    },
  });

  function resetForm() {
    setLines([{ ...emptyLine }]);
    setCustomer("");
    setCurrency("UZS");
    setDiscount("0.00");
    setInitialPayment("");
    setPaymentMethod("cash");
    setNotes("");
  }

  const productMap = useMemo(
    () => new Map((products.data ?? []).map((product) => [product.id, product])),
    [products.data],
  );
  const subtotal = lines.reduce((total, line) => {
    const product = productMap.get(Number(line.product));
    return total + (product ? Number(product.unit_price) * Number(line.quantity || 0) : 0);
  }, 0);
  const estimatedTotal = Math.max(0, subtotal - Number(discount || 0));
  const saleError = saleMutation.error ?? paymentMutation.error ?? websiteMutation.error;
  const canDiscount = role === "ADMIN" || role === "MANAGER";

  function submitSale(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const input: OrderInput = {
      customer: customer ? Number(customer) : null,
      currency,
      discount_amount: canDiscount ? discount : "0.00",
      initial_payment_amount: initialPayment || "0.00",
      payment_method: paymentMethod,
      notes,
      items: lines.map((line) => ({
        product: Number(line.product),
        quantity: Number(line.quantity),
      })),
    };
    saleMutation.mutate({ input, key: saleKey });
  }

  function submitPayment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!paymentOrder) return;
    paymentMutation.mutate({
      orderId: paymentOrder.id,
      amount: paymentAmount,
      method: extraPaymentMethod,
      key: paymentKey,
    });
  }

  const error = saleError ?? orders.error ?? products.error ?? customers.error;
  const pageCount = Math.max(1, Math.ceil((orders.data?.count ?? 0) / 50));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4"><div><h2 className="text-2xl font-semibold tracking-tight">Продажи и заказы</h2><p className="mt-1.5 text-sm text-muted-foreground">Оформление продажи атомарно списывает товар и записывает оплату.</p></div><Button onClick={() => { resetForm(); setSaleKey(crypto.randomUUID()); setSaleOpen(true); }}><Plus size={16} />Новая продажа</Button></div>
      {error && <div role="alert" className="rounded-lg border border-destructive/30 bg-destructive/5 px-4 py-3 text-sm text-destructive">{errorText(error)}</div>}
      {saleOpen && <Card><CardContent className="p-5">
        <div className="mb-4 flex items-center justify-between"><div className="flex items-center gap-2"><ShoppingCart size={18} className="text-primary" /><h3 className="font-semibold">Оформление продажи</h3></div><Button variant="ghost" size="icon" aria-label="Закрыть продажу" onClick={() => setSaleOpen(false)}><X size={17} /></Button></div>
        {(products.isError || customers.isError) && <p role="alert" className="mb-3 text-sm text-destructive">{errorText(products.error ?? customers.error)}</p>}
        <form className="space-y-4" onSubmit={submitSale}>
          <div className="grid gap-3 sm:grid-cols-3">
            <label className="text-sm">Клиент<select className="form-input mt-1" value={customer} onChange={(event) => setCustomer(event.target.value)}><option value="">Розничный покупатель</option>{customers.data?.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
            <label className="text-sm">Валюта продажи<select className="form-input mt-1" value={currency} onChange={(event) => setCurrency(event.target.value as "UZS" | "USD")}><option value="UZS">UZS</option><option value="USD">USD</option></select></label>
            <label className="text-sm">Скидка {canDiscount ? "" : "(только администратор/менеджер)"}<input type="number" min="0" max={subtotal} step="0.01" disabled={!canDiscount} className="form-input mt-1" value={discount} onChange={(event) => setDiscount(event.target.value)} /></label>
          </div>
          <div className="space-y-2">
            {lines.map((line, index) => <div key={index} className="grid items-end gap-2 sm:grid-cols-[1fr_150px_auto]">
              <label className="text-sm">Товар<select required className="form-input mt-1" value={line.product} onChange={(event) => setLines(lines.map((item, row) => row === index ? { ...item, product: event.target.value } : item))}><option value="">Выберите товар</option>{products.data?.filter((item) => item.active && item.currency === currency).map((product) => <option key={product.id} value={product.id} disabled={product.available_stock < 1}>{product.sku} — {product.name} · {money(product.unit_price, product.currency)} · остаток {product.available_stock}</option>)}</select></label>
              <label className="text-sm">Количество<input required type="number" min="1" step="1" className="form-input mt-1" value={line.quantity} onChange={(event) => setLines(lines.map((item, row) => row === index ? { ...item, quantity: event.target.value } : item))} /></label>
              {lines.length > 1 && <Button type="button" variant="outline" aria-label={`Удалить позицию ${index + 1}`} onClick={() => setLines(lines.filter((_, row) => row !== index))}><X size={16} /></Button>}
            </div>)}
            <Button type="button" variant="outline" size="sm" onClick={() => setLines([...lines, { ...emptyLine }])}><Plus size={15} />Добавить позицию</Button>
          </div>
          <div className="grid gap-3 sm:grid-cols-3">
            <label className="text-sm">Первичная оплата<input type="number" min="0" max={estimatedTotal} step="0.01" className="form-input mt-1" value={initialPayment} onChange={(event) => setInitialPayment(event.target.value)} /></label>
            <label className="text-sm">Способ оплаты<select className="form-input mt-1" value={paymentMethod} onChange={(event) => setPaymentMethod(event.target.value as typeof paymentMethod)}><option value="cash">Наличные</option><option value="card">Карта</option><option value="bank_transfer">Перевод</option><option value="other">Другое</option></select></label>
            <div className="flex flex-col justify-end rounded-lg bg-muted/50 px-3 py-2"><span className="text-xs text-muted-foreground">Ориентировочная сумма</span><strong>{money(estimatedTotal, currency)}</strong></div>
          </div>
          <label className="block text-sm">Примечание<textarea maxLength={5000} className="form-input mt-1 min-h-16 py-2" value={notes} onChange={(event) => setNotes(event.target.value)} /></label>
          <div className="flex gap-2"><Button type="submit" disabled={saleMutation.isPending || products.isPending}>{saleMutation.isPending ? "Проводим продажу..." : "Оформить и списать товар"}</Button><Button type="button" variant="outline" onClick={() => setSaleOpen(false)}>Отмена</Button></div>
        </form>
      </CardContent></Card>}

      {paymentOrder && <Card><CardContent className="p-5"><div className="mb-4 flex items-center justify-between"><h3 className="font-semibold">Оплата заказа {paymentOrder.number}</h3><Button variant="ghost" size="icon" aria-label="Закрыть оплату" onClick={() => setPaymentOrder(null)}><X size={17} /></Button></div><p className="mb-4 text-sm text-muted-foreground">К оплате: {money(paymentOrder.balance_due, paymentOrder.currency)}</p><form className="grid gap-3 sm:grid-cols-3" onSubmit={submitPayment}><label className="text-sm">Сумма<input required type="number" min="0.01" max={paymentOrder.balance_due} step="0.01" className="form-input mt-1" value={paymentAmount} onChange={(event) => setPaymentAmount(event.target.value)} /></label><label className="text-sm">Способ оплаты<select className="form-input mt-1" value={extraPaymentMethod} onChange={(event) => setExtraPaymentMethod(event.target.value as typeof extraPaymentMethod)}><option value="cash">Наличные</option><option value="card">Карта</option><option value="bank_transfer">Перевод</option><option value="other">Другое</option></select></label><div className="flex items-end"><Button type="submit" disabled={paymentMutation.isPending}><CreditCard size={16} />{paymentMutation.isPending ? "Запись..." : "Зарегистрировать оплату"}</Button></div></form></CardContent></Card>}

      <Card><CardContent className="p-0">
        {orders.isPending ? <div className="p-8 text-center text-sm text-muted-foreground">Загружаем заказы...</div>
          : orders.isError ? <div role="alert" className="p-8 text-center text-sm text-destructive">{errorText(orders.error)}</div>
            : orders.data?.results.length === 0 ? <div className="p-12 text-center"><p className="font-medium">Продаж пока нет</p><p className="mt-1 text-sm text-muted-foreground">Создайте первую продажу, чтобы увидеть её здесь.</p></div>
              : <div className="overflow-x-auto"><table className="w-full min-w-[850px] text-left text-sm"><thead className="border-b border-border bg-muted/40 text-xs text-muted-foreground"><tr><th className="px-5 py-3 font-medium">Заказ</th><th className="px-5 py-3 font-medium">Покупатель</th><th className="px-5 py-3 font-medium">Дата</th><th className="px-5 py-3 font-medium">Сумма</th><th className="px-5 py-3 font-medium">Оплачено</th><th className="px-5 py-3 font-medium">Долг</th><th className="px-5 py-3 text-right font-medium">Действие</th></tr></thead><tbody className="divide-y divide-border">{orders.data?.results.map((order) => <tr key={order.id}><td className="px-5 py-3.5"><div className="font-medium">{order.number}</div><div className="text-xs text-muted-foreground">{order.items.length} поз.</div>{order.number.startsWith("WEB-") && <div className="text-xs text-muted-foreground">{order.status === "draft" ? "Сайт · новый заказ" : order.status === "cancelled" ? "Сайт · отменён" : "Сайт · проведён"}</div>}</td><td className="px-5 py-3.5">{order.customer_name || "Розничный покупатель"}{order.number.startsWith("WEB-") && <div className="mt-1 text-xs text-muted-foreground">{[order.customer_phone, order.delivery_address, order.notes].filter(Boolean).join(" · ")}</div>}</td><td className="px-5 py-3.5">{order.placed_at ? new Date(order.placed_at).toLocaleString("ru-RU") : "—"}</td><td className="px-5 py-3.5">{money(order.total, order.currency)}</td><td className="px-5 py-3.5">{money(order.paid_amount, order.currency)}</td><td className="px-5 py-3.5">{money(order.balance_due, order.currency)}</td>              <td className="px-5 py-3.5 text-right">{order.number.startsWith("WEB-") && order.status === "draft" && canDiscount && <div className="inline-flex gap-2"><Button size="sm" disabled={websiteMutation.isPending} onClick={() => websiteMutation.mutate({ orderId: order.id, action: "fulfill" })}>Провести</Button><Button variant="outline" size="sm" disabled={websiteMutation.isPending} onClick={() => websiteMutation.mutate({ orderId: order.id, action: "cancel" })}>Отменить</Button></div>}{order.status === "fulfilled" && Number(order.balance_due) > 0 && <Button variant="outline" size="sm" onClick={() => { setPaymentOrder(order); setPaymentAmount(order.balance_due); setPaymentKey(crypto.randomUUID()); }}><CreditCard size={14} />Оплатить</Button>}</td></tr>)}</tbody></table></div>}
      </CardContent></Card>
      {orders.data && orders.data.count > 50 && <div className="flex items-center justify-between text-sm"><span className="text-muted-foreground">Всего заказов: {orders.data.count}</span><div className="flex gap-2"><Button variant="outline" disabled={page <= 1} onClick={() => setPage((value) => value - 1)}>Назад</Button><span className="px-2 py-2">{page} / {pageCount}</span><Button variant="outline" disabled={page >= pageCount} onClick={() => setPage((value) => value + 1)}>Далее</Button></div></div>}
    </div>
  );
}
