import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Pencil, Plus, Search, X } from "lucide-react";
import { toast } from "sonner";
import { Button } from "../components/ui/button";
import { Card, CardContent } from "../components/ui/card";
import {
  createSupplier,
  getSuppliers,
  updateSupplier,
  type Supplier,
  type SupplierInput,
} from "../lib/api";

const empty: SupplierInput = {
  name: "",
  contact_name: "",
  email: "",
  phone: "",
  website: "",
  notes: "",
};

function errorText(error: unknown) {
  return error instanceof Error ? error.message : "Не удалось выполнить операцию.";
}

export function SuppliersPage() {
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [searchText, setSearchText] = useState("");
  const [selected, setSelected] = useState<Supplier | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [form, setForm] = useState<SupplierInput>(empty);
  const queryClient = useQueryClient();
  const suppliers = useQuery({
    queryKey: ["suppliers", page, searchText],
    queryFn: () => getSuppliers(page, searchText),
  });
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["suppliers"] });
  const create = useMutation({
    mutationFn: createSupplier,
    onSuccess: async () => {
      await refresh();
      toast.success("Поставщик добавлен");
      setFormOpen(false);
      setForm(empty);
    },
  });
  const update = useMutation({
    mutationFn: ({ id, input }: { id: number; input: Partial<SupplierInput> }) => updateSupplier(id, input),
    onSuccess: async () => {
      await refresh();
      toast.success("Данные поставщика обновлены");
      setFormOpen(false);
      setSelected(null);
    },
  });
  const error = create.error ?? update.error;

  function openCreate() {
    setSelected(null);
    setForm(empty);
    setFormOpen(true);
  }

  function openEdit(supplier: Supplier) {
    setSelected(supplier);
    setForm({
      name: supplier.name,
      contact_name: supplier.contact_name,
      email: supplier.email,
      phone: supplier.phone,
      website: supplier.website,
      notes: supplier.notes,
    });
    setFormOpen(true);
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (selected) update.mutate({ id: selected.id, input: form });
    else create.mutate(form);
  }

  const result = suppliers.data;
  const pages = Math.max(1, Math.ceil((result?.count ?? 0) / 50));
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4"><div><h2 className="text-2xl font-semibold tracking-tight">Поставщики</h2><p className="mt-1.5 text-sm text-muted-foreground">Контакты и реквизиты поставщиков StorePCShop.</p></div><Button onClick={openCreate}><Plus size={16} />Добавить поставщика</Button></div>
      {error && <div role="alert" className="rounded-lg border border-destructive/30 bg-destructive/5 px-4 py-3 text-sm text-destructive">{errorText(error)}</div>}
      <form className="flex gap-2" onSubmit={(event) => { event.preventDefault(); setPage(1); setSearchText(search); }}><div className="flex h-10 max-w-lg flex-1 items-center gap-2 rounded-lg border border-border bg-card px-3"><Search size={16} className="text-muted-foreground" /><input aria-label="Поиск поставщиков" className="w-full bg-transparent text-sm outline-none" placeholder="Название, контакт, телефон" value={search} onChange={(event) => setSearch(event.target.value)} /></div><Button type="submit" variant="outline">Найти</Button></form>
      {formOpen && <Card><CardContent className="p-5"><div className="mb-4 flex items-center justify-between"><h3 className="font-semibold">{selected ? "Редактирование поставщика" : "Новый поставщик"}</h3><Button variant="ghost" size="icon" aria-label="Закрыть форму поставщика" onClick={() => setFormOpen(false)}><X size={17} /></Button></div><form className="grid gap-3 sm:grid-cols-2" onSubmit={submit}>
        <label className="text-sm">Название<input required maxLength={200} className="form-input mt-1" value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} /></label>
        <label className="text-sm">Контактное лицо<input maxLength={160} className="form-input mt-1" value={form.contact_name} onChange={(event) => setForm({ ...form, contact_name: event.target.value })} /></label>
        <label className="text-sm">Телефон<input maxLength={40} className="form-input mt-1" value={form.phone} onChange={(event) => setForm({ ...form, phone: event.target.value })} /></label>
        <label className="text-sm">Email<input type="email" maxLength={254} className="form-input mt-1" value={form.email} onChange={(event) => setForm({ ...form, email: event.target.value })} /></label>
        <label className="text-sm">Веб-сайт<input type="url" className="form-input mt-1" value={form.website} onChange={(event) => setForm({ ...form, website: event.target.value })} /></label>
        <label className="text-sm">Заметки<input className="form-input mt-1" value={form.notes} onChange={(event) => setForm({ ...form, notes: event.target.value })} /></label>
        <div className="flex gap-2 sm:col-span-2"><Button type="submit" disabled={create.isPending || update.isPending}>{create.isPending || update.isPending ? "Сохранение..." : "Сохранить"}</Button><Button type="button" variant="outline" onClick={() => setFormOpen(false)}>Отмена</Button></div>
      </form></CardContent></Card>}
      <Card><CardContent className="p-0">{suppliers.isPending ? <div className="p-8 text-center text-sm text-muted-foreground">Загружаем поставщиков...</div>
        : suppliers.isError ? <div role="alert" className="p-8 text-center text-sm text-destructive">{errorText(suppliers.error)}</div>
          : result?.results.length === 0 ? <div className="p-12 text-center"><p className="font-medium">Поставщиков не найдено</p><p className="mt-1 text-sm text-muted-foreground">Добавьте первую запись поставщика.</p></div>
            : <div className="overflow-x-auto"><table className="w-full min-w-[760px] text-left text-sm"><thead className="border-b border-border bg-muted/40 text-xs text-muted-foreground"><tr><th className="px-5 py-3 font-medium">Поставщик</th><th className="px-5 py-3 font-medium">Контакт</th><th className="px-5 py-3 font-medium">Телефон</th><th className="px-5 py-3 font-medium">Email</th><th className="px-5 py-3 text-right font-medium">Действия</th></tr></thead><tbody className="divide-y divide-border">{result?.results.map((supplier) => <tr key={supplier.id}><td className="px-5 py-3.5"><div className="font-medium">{supplier.name}</div>{supplier.website && <a className="text-xs text-primary hover:underline" href={supplier.website} target="_blank" rel="noreferrer">{supplier.website}</a>}</td><td className="px-5 py-3.5">{supplier.contact_name || "—"}</td><td className="px-5 py-3.5">{supplier.phone || "—"}</td><td className="px-5 py-3.5">{supplier.email || "—"}</td><td className="px-5 py-3.5 text-right"><Button variant="ghost" size="icon" aria-label={`Изменить ${supplier.name}`} onClick={() => openEdit(supplier)}><Pencil size={15} /></Button></td></tr>)}</tbody></table></div>}
      </CardContent></Card>
      {result && result.count > 50 && <div className="flex items-center justify-between text-sm"><span className="text-muted-foreground">Всего: {result.count}</span><div className="flex gap-2"><Button variant="outline" disabled={page <= 1} onClick={() => setPage((value) => value - 1)}>Назад</Button><span className="px-2 py-2">{page} / {pages}</span><Button variant="outline" disabled={page >= pages} onClick={() => setPage((value) => value + 1)}>Далее</Button></div></div>}
    </div>
  );
}
