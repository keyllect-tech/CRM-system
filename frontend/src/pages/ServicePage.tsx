import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, ShieldCheck, Wrench, X } from "lucide-react";
import { toast } from "sonner";
import { Button } from "../components/ui/button";
import { Card, CardContent } from "../components/ui/card";
import {
  createRepair,
  createWarranty,
  getContacts,
  getOrders,
  getAllProducts,
  getRepairs,
  getWarranties,
  updateRepair,
  type RepairRequest,
  type RepairInput,
} from "../lib/api";

const statuses: RepairRequest["status"][] = ["open", "diagnosis", "in_progress", "waiting_parts", "completed", "cancelled"];
const statusNames: Record<RepairRequest["status"], string> = {
  open: "Принята",
  diagnosis: "Диагностика",
  in_progress: "В работе",
  waiting_parts: "Ожидает запчасти",
  completed: "Завершена",
  cancelled: "Отменена",
};

function errorText(error: unknown) {
  return error instanceof Error ? error.message : "Не удалось выполнить операцию.";
}

export function ServicePage() {
  const [repairOpen, setRepairOpen] = useState(false);
  const [warrantyOpen, setWarrantyOpen] = useState(false);
  const [repairForm, setRepairForm] = useState<RepairInput>({
    product: 0,
    problem_description: "",
    contact: null,
    warranty: null,
  });
  const [warrantyForm, setWarrantyForm] = useState({
    order_item: "",
    serial_number: "",
    starts_on: new Date().toISOString().slice(0, 10),
    ends_on: "",
    terms: "",
  });
  const queryClient = useQueryClient();
  const repairs = useQuery({ queryKey: ["repairs"], queryFn: () => getRepairs() });
  const warranties = useQuery({ queryKey: ["warranties"], queryFn: () => getWarranties() });
  const products = useQuery({ queryKey: ["products", "service"], queryFn: () => getAllProducts({ active: "true" }) });
  const contacts = useQuery({ queryKey: ["contacts", "service"], queryFn: () => getContacts() });
  const orders = useQuery({ queryKey: ["orders", "service"], queryFn: () => getOrders() });
  const invalidate = async () => Promise.all([
    queryClient.invalidateQueries({ queryKey: ["repairs"] }),
    queryClient.invalidateQueries({ queryKey: ["warranties"] }),
  ]);
  const createRepairMutation = useMutation({
    mutationFn: createRepair,
    onSuccess: async () => {
      await invalidate();
      toast.success("Обращение принято");
      setRepairOpen(false);
      setRepairForm({ product: 0, problem_description: "", contact: null, warranty: null });
    },
  });
  const updateRepairMutation = useMutation({
    mutationFn: ({ id, status }: { id: number; status: RepairRequest["status"] }) => updateRepair(id, { status }),
    onSuccess: async () => {
      await invalidate();
      toast.success("Статус ремонта обновлён");
    },
  });
  const createWarrantyMutation = useMutation({
    mutationFn: createWarranty,
    onSuccess: async () => {
      await invalidate();
      toast.success("Гарантийная запись создана");
      setWarrantyOpen(false);
    },
  });
  function submitRepair(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    createRepairMutation.mutate({
      ...repairForm,
      contact: repairForm.contact || null,
      warranty: repairForm.warranty || null,
    });
  }
  function submitWarranty(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    createWarrantyMutation.mutate({ ...warrantyForm, order_item: Number(warrantyForm.order_item) });
  }
  const items = (orders.data?.results ?? []).flatMap((order) =>
    order.items.map((item) => ({
      id: item.id,
      title: `${order.number} · ${item.product_sku} — ${item.product_name}`,
    })),
  );
  const error = createRepairMutation.error ?? updateRepairMutation.error ?? createWarrantyMutation.error ?? repairs.error ?? warranties.error ?? products.error ?? contacts.error ?? orders.error;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4"><div><h2 className="text-2xl font-semibold tracking-tight">Сервис и гарантия</h2><p className="mt-1.5 text-sm text-muted-foreground">Обращения привязаны к товарам и гарантиям в рамках StorePCShop.</p></div><div className="flex gap-2"><Button variant="outline" onClick={() => setWarrantyOpen(true)}><ShieldCheck size={16} />Выдать гарантию</Button><Button onClick={() => setRepairOpen(true)}><Plus size={16} />Принять ремонт</Button></div></div>
      {error && <div role="alert" className="rounded-lg border border-destructive/30 bg-destructive/5 px-4 py-3 text-sm text-destructive">{errorText(error)}</div>}
      {repairOpen && <Card><CardContent className="p-5"><div className="mb-4 flex items-center justify-between"><h3 className="flex items-center gap-2 font-semibold"><Wrench size={17} />Новое обращение</h3><Button variant="ghost" size="icon" aria-label="Закрыть обращение" onClick={() => setRepairOpen(false)}><X size={17} /></Button></div><form className="grid gap-3 sm:grid-cols-2" onSubmit={submitRepair}>
        <label className="text-sm">Товар<select required className="form-input mt-1" value={repairForm.product || ""} onChange={(event) => setRepairForm({ ...repairForm, product: Number(event.target.value) })}><option value="">Выберите товар</option>{products.data?.map((product) => <option key={product.id} value={product.id}>{product.sku} — {product.name}</option>)}</select></label>
        <label className="text-sm">Контакт организации (необязательно)<select className="form-input mt-1" value={repairForm.contact ?? ""} onChange={(event) => setRepairForm({ ...repairForm, contact: event.target.value ? Number(event.target.value) : null })}><option value="">Не указан</option>{contacts.data?.results.map((contact) => <option key={contact.id} value={contact.id}>{contact.first_name} {contact.last_name} · {contact.phone}</option>)}</select></label>
        <label className="text-sm sm:col-span-2">Описание проблемы<textarea required minLength={5} className="form-input mt-1 min-h-24 py-2" value={repairForm.problem_description} onChange={(event) => setRepairForm({ ...repairForm, problem_description: event.target.value })} /></label>
        <div className="flex gap-2 sm:col-span-2"><Button type="submit" disabled={createRepairMutation.isPending}>{createRepairMutation.isPending ? "Сохранение..." : "Принять обращение"}</Button><Button type="button" variant="outline" onClick={() => setRepairOpen(false)}>Отмена</Button></div>
      </form></CardContent></Card>}
      {warrantyOpen && <Card><CardContent className="p-5"><div className="mb-4 flex items-center justify-between"><h3 className="font-semibold">Новая гарантийная запись</h3><Button variant="ghost" size="icon" aria-label="Закрыть гарантию" onClick={() => setWarrantyOpen(false)}><X size={17} /></Button></div><form className="grid gap-3 sm:grid-cols-2" onSubmit={submitWarranty}>
        <label className="text-sm sm:col-span-2">Позиция продажи<select required className="form-input mt-1" value={warrantyForm.order_item} onChange={(event) => setWarrantyForm({ ...warrantyForm, order_item: event.target.value })}><option value="">Выберите позицию заказа</option>{items.map((item) => <option key={item.id} value={item.id}>{item.title}</option>)}</select></label>
        <label className="text-sm">Серийный номер<input maxLength={120} className="form-input mt-1" value={warrantyForm.serial_number} onChange={(event) => setWarrantyForm({ ...warrantyForm, serial_number: event.target.value })} /></label>
        <label className="text-sm">Начало<input required type="date" className="form-input mt-1" value={warrantyForm.starts_on} onChange={(event) => setWarrantyForm({ ...warrantyForm, starts_on: event.target.value })} /></label>
        <label className="text-sm">Окончание<input required type="date" min={warrantyForm.starts_on} className="form-input mt-1" value={warrantyForm.ends_on} onChange={(event) => setWarrantyForm({ ...warrantyForm, ends_on: event.target.value })} /></label>
        <label className="text-sm sm:col-span-2">Условия<textarea className="form-input mt-1 min-h-16 py-2" value={warrantyForm.terms} onChange={(event) => setWarrantyForm({ ...warrantyForm, terms: event.target.value })} /></label>
        <div className="flex gap-2 sm:col-span-2"><Button type="submit" disabled={createWarrantyMutation.isPending || items.length === 0}>{createWarrantyMutation.isPending ? "Сохранение..." : "Выдать гарантию"}</Button><Button type="button" variant="outline" onClick={() => setWarrantyOpen(false)}>Отмена</Button></div>
      </form>{items.length === 0 && <p className="mt-3 text-xs text-muted-foreground">Для выдачи гарантии сначала должна существовать продажа.</p>}</CardContent></Card>}
      <Card><CardContent className="p-0">{repairs.isPending ? <div className="p-8 text-center text-sm text-muted-foreground">Загружаем обращения...</div>
        : repairs.isError ? <div role="alert" className="p-8 text-center text-sm text-destructive">{errorText(repairs.error)}</div>
          : repairs.data?.results.length === 0 ? <div className="p-12 text-center"><p className="font-medium">Обращений пока нет</p><p className="mt-1 text-sm text-muted-foreground">Принятые ремонты появятся в журнале.</p></div>
            : <div className="overflow-x-auto"><table className="w-full min-w-[850px] text-left text-sm"><thead className="border-b border-border bg-muted/40 text-xs text-muted-foreground"><tr><th className="px-5 py-3 font-medium">Номер</th><th className="px-5 py-3 font-medium">Товар</th><th className="px-5 py-3 font-medium">Проблема</th><th className="px-5 py-3 font-medium">Дата</th><th className="px-5 py-3 font-medium">Статус</th></tr></thead><tbody className="divide-y divide-border">{repairs.data?.results.map((repair) => <tr key={repair.id}><td className="px-5 py-3.5 font-medium">{repair.number}</td><td className="px-5 py-3.5">{repair.product_name}</td><td className="max-w-[280px] truncate px-5 py-3.5" title={repair.problem_description}>{repair.problem_description}</td><td className="px-5 py-3.5">{new Date(repair.received_at).toLocaleDateString("ru-RU")}</td><td className="px-5 py-3.5"><select aria-label={`Статус ${repair.number}`} className="form-input w-auto" value={repair.status} onChange={(event) => updateRepairMutation.mutate({ id: repair.id, status: event.target.value as RepairRequest["status"] })}><option value={repair.status}>{statusNames[repair.status]}</option>{statuses.filter((status) => status !== repair.status).map((status) => <option key={status} value={status}>{statusNames[status]}</option>)}</select></td></tr>)}</tbody></table></div>}
      </CardContent></Card>
      <Card><CardContent className="p-0">{warranties.isPending ? <div className="p-6 text-sm text-muted-foreground">Загружаем гарантии...</div>
        : warranties.isError ? <div role="alert" className="p-6 text-sm text-destructive">{errorText(warranties.error)}</div>
          : warranties.data?.results.length === 0 ? <div className="p-8 text-center text-sm text-muted-foreground">Гарантийные записи отсутствуют.</div>
            : <div className="overflow-x-auto"><table className="w-full min-w-[650px] text-left text-sm"><thead className="border-b border-border bg-muted/40 text-xs text-muted-foreground"><tr><th className="px-5 py-3 font-medium">Заказ</th><th className="px-5 py-3 font-medium">Товар</th><th className="px-5 py-3 font-medium">Серийный номер</th><th className="px-5 py-3 font-medium">Период действия</th></tr></thead><tbody className="divide-y divide-border">{warranties.data?.results.map((warranty) => <tr key={warranty.id}><td className="px-5 py-3.5">{warranty.order_number}</td><td className="px-5 py-3.5">{warranty.product_name}</td><td className="px-5 py-3.5">{warranty.serial_number || "—"}</td><td className="px-5 py-3.5">{warranty.starts_on} — {warranty.ends_on}</td></tr>)}</tbody></table></div>}
      </CardContent></Card>
    </div>
  );
}
