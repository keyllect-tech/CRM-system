import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Pencil, Plus, Trash2, X } from "lucide-react";
import { toast } from "sonner";
import { Button } from "../components/ui/button";
import { Card, CardContent } from "../components/ui/card";
import {
  createOrganization,
  deleteOrganization,
  getOrganizations,
  updateOrganization,
  type Organization,
} from "../lib/api";

type Form = { name: string; website: string; phone: string };
const empty: Form = { name: "", website: "", phone: "" };
function errorText(error: unknown) {
  return error instanceof Error ? error.message : "Не удалось выполнить операцию.";
}

export function OrganizationsPage() {
  const [formOpen, setFormOpen] = useState(false);
  const [selected, setSelected] = useState<Organization | null>(null);
  const [form, setForm] = useState<Form>(empty);
  const queryClient = useQueryClient();
  const organizations = useQuery({ queryKey: ["organizations"], queryFn: () => getOrganizations() });
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["organizations"] });
  const create = useMutation({ mutationFn: createOrganization, onSuccess: async () => { await refresh(); toast.success("Контрагент добавлен"); setFormOpen(false); setForm(empty); } });
  const update = useMutation({ mutationFn: ({ id, data }: { id: number; data: Partial<Form> }) => updateOrganization(id, data), onSuccess: async () => { await refresh(); toast.success("Данные контрагента обновлены"); setFormOpen(false); setSelected(null); } });
  const remove = useMutation({ mutationFn: deleteOrganization, onSuccess: async () => { await refresh(); toast.success("Контрагент удалён"); } });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (selected) update.mutate({ id: selected.id, data: form });
    else create.mutate(form);
  }
  const error = create.error ?? update.error ?? remove.error ?? organizations.error;
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4"><div><h2 className="text-2xl font-semibold tracking-tight">Контрагенты</h2><p className="mt-1.5 text-sm text-muted-foreground">Компании и организации-клиенты CRM, отдельно от Business StorePCShop.</p></div><Button onClick={() => { setSelected(null); setForm(empty); setFormOpen(true); }}><Plus size={16} />Добавить контрагента</Button></div>
      {error && <div role="alert" className="rounded-lg border border-destructive/30 bg-destructive/5 px-4 py-3 text-sm text-destructive">{errorText(error)}</div>}
      {formOpen && <Card><CardContent className="p-5"><div className="mb-4 flex items-center justify-between"><h3 className="font-semibold">{selected ? "Редактирование контрагента" : "Новый контрагент"}</h3><Button variant="ghost" size="icon" aria-label="Закрыть форму контрагента" onClick={() => setFormOpen(false)}><X size={17} /></Button></div><form className="grid gap-3 sm:grid-cols-3" onSubmit={submit}><label className="text-sm">Название<input required maxLength={200} className="form-input mt-1" value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} /></label><label className="text-sm">Телефон<input maxLength={40} className="form-input mt-1" value={form.phone} onChange={(event) => setForm({ ...form, phone: event.target.value })} /></label><label className="text-sm">Сайт<input type="url" className="form-input mt-1" value={form.website} onChange={(event) => setForm({ ...form, website: event.target.value })} /></label><div className="flex gap-2 sm:col-span-3"><Button type="submit" disabled={create.isPending || update.isPending}>Сохранить</Button><Button type="button" variant="outline" onClick={() => setFormOpen(false)}>Отмена</Button></div></form></CardContent></Card>}
      <Card><CardContent className="p-0">{organizations.isPending ? <div className="p-8 text-center text-sm text-muted-foreground">Загружаем контрагентов...</div>
        : organizations.isError ? <div className="p-8 text-center text-sm text-destructive">{errorText(organizations.error)}</div>
          : organizations.data?.results.length === 0 ? <div className="p-12 text-center"><p className="font-medium">Контрагенты не добавлены</p><p className="mt-1 text-sm text-muted-foreground">Создайте первую организацию-контрагента.</p></div>
            : <div className="overflow-x-auto"><table className="w-full min-w-[640px] text-left text-sm"><thead className="border-b border-border bg-muted/40 text-xs text-muted-foreground"><tr><th className="px-5 py-3 font-medium">Организация</th><th className="px-5 py-3 font-medium">Телефон</th><th className="px-5 py-3 font-medium">Веб-сайт</th><th className="px-5 py-3 text-right font-medium">Действия</th></tr></thead><tbody className="divide-y divide-border">{organizations.data?.results.map((organization) => <tr key={organization.id}><td className="px-5 py-3.5 font-medium">{organization.name}</td><td className="px-5 py-3.5">{organization.phone || "—"}</td><td className="px-5 py-3.5">{organization.website || "—"}</td><td className="px-5 py-3.5 text-right"><Button variant="ghost" size="icon" aria-label={`Изменить ${organization.name}`} onClick={() => { setSelected(organization); setForm({ name: organization.name, phone: organization.phone, website: organization.website }); setFormOpen(true); }}><Pencil size={15} /></Button><Button variant="ghost" size="icon" aria-label={`Удалить ${organization.name}`} onClick={() => { if (window.confirm(`Удалить контрагента «${organization.name}»? Связанные контакты могут быть удалены.`)) remove.mutate(organization.id); }}><Trash2 size={15} /></Button></td></tr>)}</tbody></table></div>}
      </CardContent></Card>
    </div>
  );
}
