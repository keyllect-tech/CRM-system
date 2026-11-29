import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Pencil, Plus, Search, Trash2, X } from "lucide-react";
import { toast } from "sonner";
import { Button } from "../components/ui/button";
import { Card, CardContent } from "../components/ui/card";
import {
  createCustomer,
  deleteCustomer,
  getCustomers,
  updateCustomer,
  type BusinessRole,
  type Customer,
  type CustomerInput,
} from "../lib/api";

const blankCustomer: CustomerInput = {
  kind: "individual",
  name: "",
  phone: "",
  email: "",
  address: "",
  notes: "",
};

function message(error: unknown) {
  return error instanceof Error ? error.message : "Не удалось выполнить операцию.";
}

export function CustomersPage({ role }: { role: BusinessRole }) {
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [queryText, setQueryText] = useState("");
  const [selected, setSelected] = useState<Customer | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [form, setForm] = useState<CustomerInput>(blankCustomer);
  const queryClient = useQueryClient();
  const customers = useQuery({
    queryKey: ["customers", page, queryText],
    queryFn: () => getCustomers(page, queryText),
  });
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["customers"] });
  const create = useMutation({
    mutationFn: createCustomer,
    onSuccess: async () => {
      await refresh();
      toast.success("Клиент добавлен");
      setSelected(null);
      setFormOpen(false);
      setForm(blankCustomer);
    },
  });
  const update = useMutation({
    mutationFn: ({ id, input }: { id: number; input: Partial<CustomerInput> }) =>
      updateCustomer(id, input),
    onSuccess: async () => {
      await refresh();
      toast.success("Карточка клиента обновлена");
      setSelected(null);
      setFormOpen(false);
    },
  });
  const remove = useMutation({
    mutationFn: deleteCustomer,
    onSuccess: async () => {
      await refresh();
      toast.success("Клиент удалён");
    },
  });
  const staffCanEdit = role !== "CASHIER";

  function openCreate() {
    setSelected(null);
    setForm(blankCustomer);
    setFormOpen(true);
  }

  function openEdit(customer: Customer) {
    setSelected(customer);
    setFormOpen(true);
    setForm({
      kind: customer.kind,
      name: customer.name,
      phone: customer.phone,
      email: customer.email,
      address: customer.address,
      notes: customer.notes,
    });
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (selected) update.mutate({ id: selected.id, input: form });
    else create.mutate(form);
  }

  const result = customers.data;
  const error = create.error ?? update.error ?? remove.error;
  const pageCount = Math.max(1, Math.ceil((result?.count ?? 0) / 50));
  const busy = create.isPending || update.isPending;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 className="text-2xl font-semibold tracking-tight">Клиенты</h2>
          <p className="mt-1.5 text-sm text-muted-foreground">Общая база клиентов StorePCShop.</p>
        </div>
        <Button onClick={openCreate}><Plus size={16} />Добавить клиента</Button>
      </div>

      {error && <div role="alert" className="rounded-lg border border-destructive/30 bg-destructive/5 px-4 py-3 text-sm text-destructive">{message(error)}</div>}

      <form className="flex gap-2" onSubmit={(event) => { event.preventDefault(); setPage(1); setQueryText(search); }}>
        <div className="flex h-10 max-w-lg flex-1 items-center gap-2 rounded-lg border border-border bg-card px-3">
          <Search size={16} className="text-muted-foreground" />
          <input aria-label="Поиск клиентов" className="w-full bg-transparent text-sm outline-none" placeholder="Имя, телефон или email" value={search} onChange={(event) => setSearch(event.target.value)} />
        </div>
        <Button variant="outline" type="submit">Найти</Button>
      </form>

      {formOpen && (
        <Card>
          <CardContent className="p-5">
            <div className="mb-4 flex items-center justify-between">
              <h3 className="font-semibold">{selected?.id ? "Редактирование клиента" : "Новый клиент"}</h3>
              <Button variant="ghost" size="icon" aria-label="Закрыть форму" onClick={() => setFormOpen(false)}><X size={17} /></Button>
            </div>
            <form className="grid gap-3 sm:grid-cols-2" onSubmit={submit}>
              <label className="text-sm">Тип
                <select className="form-input mt-1" value={form.kind} onChange={(event) => setForm({ ...form, kind: event.target.value as CustomerInput["kind"] })}>
                  <option value="individual">Физическое лицо</option><option value="company">Компания</option>
                </select>
              </label>
              <label className="text-sm">Имя / название
                <input required maxLength={200} className="form-input mt-1" value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} />
              </label>
              <label className="text-sm">Телефон
                <input maxLength={40} className="form-input mt-1" value={form.phone} onChange={(event) => setForm({ ...form, phone: event.target.value })} />
              </label>
              <label className="text-sm">Email
                <input type="email" maxLength={254} className="form-input mt-1" value={form.email} onChange={(event) => setForm({ ...form, email: event.target.value })} />
              </label>
              <label className="text-sm sm:col-span-2">Адрес
                <input className="form-input mt-1" value={form.address} onChange={(event) => setForm({ ...form, address: event.target.value })} />
              </label>
              <label className="text-sm sm:col-span-2">Заметки
                <textarea className="form-input mt-1 min-h-20 py-2" value={form.notes} onChange={(event) => setForm({ ...form, notes: event.target.value })} />
              </label>
              <div className="flex gap-2 sm:col-span-2">
                <Button type="submit" disabled={busy}>{busy ? "Сохранение..." : "Сохранить"}</Button>
                <Button type="button" variant="outline" onClick={() => setFormOpen(false)}>Отмена</Button>
              </div>
            </form>
          </CardContent>
        </Card>
      )}

      <Card><CardContent className="p-0">
        {customers.isPending ? <div className="p-8 text-center text-sm text-muted-foreground">Загружаем клиентов...</div>
          : customers.isError ? <div role="alert" className="p-8 text-center"><p className="text-sm text-destructive">{message(customers.error)}</p><Button variant="outline" className="mt-4" onClick={() => void customers.refetch()}>Повторить</Button></div>
            : result?.results.length === 0 ? <div className="p-12 text-center"><p className="font-medium">Клиентов не найдено</p><p className="mt-1 text-sm text-muted-foreground">Добавьте клиента или измените поиск.</p></div>
              : <div className="overflow-x-auto"><table className="w-full min-w-[760px] text-left text-sm">
                <thead className="border-b border-border bg-muted/40 text-xs text-muted-foreground"><tr><th className="px-5 py-3 font-medium">Клиент</th><th className="px-5 py-3 font-medium">Телефон</th><th className="px-5 py-3 font-medium">Email</th><th className="px-5 py-3 font-medium">Тип</th><th className="px-5 py-3 text-right font-medium">Действия</th></tr></thead>
                <tbody className="divide-y divide-border">{result?.results.map((customer) => <tr key={customer.id} className="hover:bg-muted/20">
                  <td className="px-5 py-3.5 font-medium">{customer.name}</td><td className="px-5 py-3.5">{customer.phone || "—"}</td><td className="px-5 py-3.5">{customer.email || "—"}</td><td className="px-5 py-3.5">{customer.kind === "company" ? "Компания" : "Физлицо"}</td>
                  <td className="px-5 py-3.5 text-right"><div className="inline-flex gap-1"><Button variant="ghost" size="icon" aria-label={`Изменить ${customer.name}`} onClick={() => openEdit(customer)}><Pencil size={15} /></Button>{staffCanEdit && <Button variant="ghost" size="icon" aria-label={`Удалить ${customer.name}`} onClick={() => { if (window.confirm(`Удалить клиента «${customer.name}»?`)) remove.mutate(customer.id); }}><Trash2 size={15} /></Button>}</div></td>
                </tr>)}</tbody>
              </table></div>}
      </CardContent></Card>
      {result && result.count > 50 && <div className="flex items-center justify-between text-sm"><span className="text-muted-foreground">Всего: {result.count}</span><div className="flex gap-2"><Button variant="outline" disabled={page <= 1} onClick={() => setPage((value) => value - 1)}>Назад</Button><span className="px-2 py-2">{page} / {pageCount}</span><Button variant="outline" disabled={page >= pageCount} onClick={() => setPage((value) => value + 1)}>Далее</Button></div></div>}
    </div>
  );
}
