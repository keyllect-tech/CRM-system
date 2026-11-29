import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, X } from "lucide-react";
import { toast } from "sonner";
import { Button } from "../components/ui/button";
import { Card, CardContent } from "../components/ui/card";
import {
  createExpense,
  getFinancialTransactions,
  getSuppliers,
  type BusinessRole,
  type ExpenseInput,
} from "../lib/api";

const initialForm: ExpenseInput = {
  amount: "",
  currency: "UZS",
  category: "",
  description: "",
  reference: "",
  receipt_reference: "",
  supplier: null,
};

function errorText(error: unknown) {
  return error instanceof Error ? error.message : "Не удалось выполнить операцию.";
}

const kindNames = { payment: "Оплата", expense: "Расход", refund: "Возврат" };

export function FinancePage({ role }: { role: BusinessRole }) {
  const [page, setPage] = useState(1);
  const [formOpen, setFormOpen] = useState(false);
  const [form, setForm] = useState(initialForm);
  const queryClient = useQueryClient();
  const transactions = useQuery({
    queryKey: ["financial-transactions", page],
    queryFn: () => getFinancialTransactions(page),
  });
  const suppliers = useQuery({
    queryKey: ["suppliers", "finance"],
    queryFn: () => getSuppliers(),
    enabled: role === "ADMIN",
  });
  const create = useMutation({
    mutationFn: createExpense,
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["financial-transactions"] }),
        queryClient.invalidateQueries({ queryKey: ["dashboard"] }),
      ]);
      toast.success("Расход зарегистрирован");
      setFormOpen(false);
      setForm(initialForm);
    },
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    create.mutate(form);
  }
  const error = create.error ?? transactions.error ?? suppliers.error;
  const result = transactions.data;
  const pages = Math.max(1, Math.ceil((result?.count ?? 0) / 50));
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4"><div><h2 className="text-2xl font-semibold tracking-tight">Финансы</h2><p className="mt-1.5 text-sm text-muted-foreground">Проведённые оплаты и зарегистрированные расходы.</p></div>{role === "ADMIN" && <Button onClick={() => setFormOpen(true)}><Plus size={16} />Добавить расход</Button>}</div>
      {error && <div role="alert" className="rounded-lg border border-destructive/30 bg-destructive/5 px-4 py-3 text-sm text-destructive">{errorText(error)}</div>}
      {formOpen && role === "ADMIN" && <Card><CardContent className="p-5"><div className="mb-4 flex items-center justify-between"><h3 className="font-semibold">Новый расход</h3><Button variant="ghost" size="icon" aria-label="Закрыть форму расхода" onClick={() => setFormOpen(false)}><X size={17} /></Button></div><form className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3" onSubmit={submit}>
        <label className="text-sm">Сумма<input required type="number" min="0.01" step="0.01" className="form-input mt-1" value={form.amount} onChange={(event) => setForm({ ...form, amount: event.target.value })} /></label>
        <label className="text-sm">Валюта<select className="form-input mt-1" value={form.currency} onChange={(event) => setForm({ ...form, currency: event.target.value as ExpenseInput["currency"] })}><option value="UZS">UZS</option><option value="USD">USD</option></select></label>
        <label className="text-sm">Категория<input required maxLength={100} className="form-input mt-1" value={form.category} onChange={(event) => setForm({ ...form, category: event.target.value })} /></label>
        <label className="text-sm">Поставщик<select className="form-input mt-1" value={form.supplier ?? ""} onChange={(event) => setForm({ ...form, supplier: event.target.value ? Number(event.target.value) : null })}><option value="">Не указан</option>{suppliers.data?.results.map((supplier) => <option key={supplier.id} value={supplier.id}>{supplier.name}</option>)}</select></label>
        <label className="text-sm">Документ<input maxLength={120} className="form-input mt-1" value={form.reference} onChange={(event) => setForm({ ...form, reference: event.target.value })} /></label>
        <label className="text-sm">Чек / квитанция<input maxLength={160} className="form-input mt-1" value={form.receipt_reference} onChange={(event) => setForm({ ...form, receipt_reference: event.target.value })} /></label>
        <label className="text-sm lg:col-span-3">Описание<input maxLength={240} className="form-input mt-1" value={form.description} onChange={(event) => setForm({ ...form, description: event.target.value })} /></label>
        <div className="flex gap-2 lg:col-span-3"><Button type="submit" disabled={create.isPending}>{create.isPending ? "Сохранение..." : "Зарегистрировать расход"}</Button><Button type="button" variant="outline" onClick={() => setFormOpen(false)}>Отмена</Button></div>
      </form></CardContent></Card>}
      <Card><CardContent className="p-0">{transactions.isPending ? <div className="p-8 text-center text-sm text-muted-foreground">Загружаем операции...</div>
        : transactions.isError ? <div role="alert" className="p-8 text-center text-sm text-destructive">{errorText(transactions.error)}</div>
          : result?.results.length === 0 ? <div className="p-12 text-center"><p className="font-medium">Финансовых операций пока нет</p><p className="mt-1 text-sm text-muted-foreground">Оплаты появятся после проведения продаж.</p></div>
            : <div className="overflow-x-auto"><table className="w-full min-w-[780px] text-left text-sm"><thead className="border-b border-border bg-muted/40 text-xs text-muted-foreground"><tr><th className="px-5 py-3 font-medium">Дата</th><th className="px-5 py-3 font-medium">Тип</th><th className="px-5 py-3 font-medium">Сумма</th><th className="px-5 py-3 font-medium">Категория / способ</th><th className="px-5 py-3 font-medium">Поставщик</th><th className="px-5 py-3 font-medium">Документ</th></tr></thead><tbody className="divide-y divide-border">{result?.results.map((item) => <tr key={item.id}><td className="px-5 py-3.5">{new Date(item.occurred_at).toLocaleString("ru-RU")}</td><td className="px-5 py-3.5">{kindNames[item.kind]}</td><td className="px-5 py-3.5 font-medium">{Number(item.amount).toLocaleString("ru-RU")} {item.currency}</td><td className="px-5 py-3.5">{item.expense_category || item.payment_method || item.description || "—"}</td><td className="px-5 py-3.5">{item.supplier_name || "—"}</td><td className="px-5 py-3.5">{item.reference || "—"}</td></tr>)}</tbody></table></div>}
      </CardContent></Card>
      {result && result.count > 50 && <div className="flex items-center justify-between text-sm"><span className="text-muted-foreground">Всего операций: {result.count}</span><div className="flex gap-2"><Button variant="outline" disabled={page <= 1} onClick={() => setPage((value) => value - 1)}>Назад</Button><span className="px-2 py-2">{page} / {pages}</span><Button variant="outline" disabled={page >= pages} onClick={() => setPage((value) => value + 1)}>Далее</Button></div></div>}
    </div>
  );
}
