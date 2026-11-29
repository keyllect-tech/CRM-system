import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDownToLine, ArrowUpFromLine, Plus } from "lucide-react";
import { toast } from "sonner";
import { Button } from "../components/ui/button";
import { Card, CardContent } from "../components/ui/card";
import {
  createStockMovement,
  getDashboardStats,
  getAllProducts,
  getStockMovements,
  getWarehouses,
  type StockMovementInput,
} from "../lib/api";

type MovementForm = {
  product: string;
  kind: "receipt" | "issue" | "adjustment";
  quantity: string;
  direction: "add" | "remove";
  unit_cost: string;
  reference: string;
  note: string;
};

const initialForm: MovementForm = {
  product: "",
  kind: "receipt",
  quantity: "",
  direction: "add",
  unit_cost: "",
  reference: "",
  note: "",
};

function errorText(error: unknown) {
  return error instanceof Error ? error.message : "Не удалось выполнить операцию.";
}

const movementNames: Record<string, string> = {
  receipt: "Приёмка",
  issue: "Расход",
  adjustment: "Корректировка",
  transfer: "Перемещение",
};

export function InventoryPage() {
  const [form, setForm] = useState(initialForm);
  const [page, setPage] = useState(1);
  const queryClient = useQueryClient();
  const products = useQuery({ queryKey: ["products", "inventory"], queryFn: () => getAllProducts({ active: "true" }) });
  const warehouses = useQuery({ queryKey: ["warehouses"], queryFn: getWarehouses });
  const dashboard = useQuery({ queryKey: ["dashboard"], queryFn: getDashboardStats });
  const movements = useQuery({
    queryKey: ["stock-movements", page],
    queryFn: () => getStockMovements(page),
  });
  const mutation = useMutation({
    mutationFn: createStockMovement,
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["stock-movements"] }),
        queryClient.invalidateQueries({ queryKey: ["products"] }),
        queryClient.invalidateQueries({ queryKey: ["dashboard"] }),
      ]);
      toast.success("Складское движение зарегистрировано");
      setForm(initialForm);
    },
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const warehouse = warehouses.data?.results.find((item) => item.active);
    if (!warehouse) {
      toast.error("Нет активного склада для операции.");
      return;
    }
    let input: StockMovementInput;
    if (form.kind === "receipt") {
      input = {
        product: Number(form.product),
        kind: form.kind,
        quantity: Number(form.quantity),
        destination_warehouse: warehouse.id,
        unit_cost: form.unit_cost || null,
        reference: form.reference,
        note: form.note,
      };
    } else if (form.kind === "issue" || (form.kind === "adjustment" && form.direction === "remove")) {
      input = {
        product: Number(form.product),
        kind: form.kind,
        quantity: Number(form.quantity),
        source_warehouse: warehouse.id,
        reference: form.reference,
        note: form.note,
      };
    } else {
      input = {
        product: Number(form.product),
        kind: form.kind,
        quantity: Number(form.quantity),
        destination_warehouse: warehouse.id,
        unit_cost: form.unit_cost || null,
        reference: form.reference,
        note: form.note,
      };
    }
    mutation.mutate(input);
  }

  const error = mutation.error ?? products.error ?? warehouses.error ?? movements.error ?? dashboard.error;
  const pageCount = Math.max(1, Math.ceil((movements.data?.count ?? 0) / 50));
  const activeProducts = products.data ?? [];
  const activeWarehouse = warehouses.data?.results.find((warehouse) => warehouse.active);

  return (
    <div className="space-y-6">
      <div><h2 className="text-2xl font-semibold tracking-tight">Склад и остатки</h2><p className="mt-1.5 text-sm text-muted-foreground">Остатки рассчитываются из журнала складских движений.</p></div>
      {error && <div role="alert" className="rounded-lg border border-destructive/30 bg-destructive/5 px-4 py-3 text-sm text-destructive">{errorText(error)}</div>}
      <div className="grid gap-4 sm:grid-cols-2">
        <Card><CardContent className="p-5"><div className="flex items-center gap-2 text-sm text-muted-foreground"><ArrowDownToLine size={16} />Активный склад</div><p className="mt-3 text-lg font-semibold">{warehouses.isPending ? "Загрузка..." : activeWarehouse?.name ?? "Не настроен"}</p><p className="mt-1 text-xs text-muted-foreground">{activeWarehouse?.code ?? "Проверьте настройки склада"}</p></CardContent></Card>
        <Card><CardContent className="p-5"><div className="flex items-center gap-2 text-sm text-muted-foreground"><ArrowUpFromLine size={16} />Позиций в остатке</div><p className="mt-3 text-lg font-semibold">{dashboard.isPending ? "Загрузка..." : (dashboard.data?.stock_units ?? 0).toLocaleString("ru-RU")}</p><p className="mt-1 text-xs text-muted-foreground">Количество единиц по всем товарам</p></CardContent></Card>
      </div>
      <Card><CardContent className="p-5">
        <h3 className="mb-4 font-semibold">Новое складское движение</h3>
        <form className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3" onSubmit={submit}>
          <label className="text-sm">Товар<select required className="form-input mt-1" value={form.product} onChange={(event) => setForm({ ...form, product: event.target.value })}><option value="">Выберите товар</option>{activeProducts.map((product) => <option key={product.id} value={product.id}>{product.sku} — {product.name} (остаток {product.available_stock})</option>)}</select></label>
          <label className="text-sm">Операция<select className="form-input mt-1" value={form.kind} onChange={(event) => setForm({ ...form, kind: event.target.value as MovementForm["kind"] })}><option value="receipt">Приёмка</option><option value="issue">Расход</option><option value="adjustment">Корректировка</option></select></label>
          {form.kind === "adjustment" && <label className="text-sm">Направление<select className="form-input mt-1" value={form.direction} onChange={(event) => setForm({ ...form, direction: event.target.value as MovementForm["direction"] })}><option value="add">Увеличить остаток</option><option value="remove">Уменьшить остаток</option></select></label>}
          <label className="text-sm">Количество<input required type="number" min="1" step="1" className="form-input mt-1" value={form.quantity} onChange={(event) => setForm({ ...form, quantity: event.target.value })} /></label>
          {(form.kind === "receipt" || (form.kind === "adjustment" && form.direction === "add")) && <label className="text-sm">Себестоимость за единицу<input type="number" min="0" step="0.01" className="form-input mt-1" value={form.unit_cost} onChange={(event) => setForm({ ...form, unit_cost: event.target.value })} /></label>}
          <label className="text-sm">Ссылка / документ<input maxLength={120} className="form-input mt-1" value={form.reference} onChange={(event) => setForm({ ...form, reference: event.target.value })} /></label>
          <label className="text-sm lg:col-span-2">Примечание<input className="form-input mt-1" value={form.note} onChange={(event) => setForm({ ...form, note: event.target.value })} /></label>
          <div className="flex items-end"><Button type="submit" disabled={mutation.isPending || warehouses.isPending || products.isPending}><Plus size={16} />{mutation.isPending ? "Запись..." : "Зарегистрировать движение"}</Button></div>
        </form>
      </CardContent></Card>
      <Card><CardContent className="p-0">
        {movements.isPending ? <div className="p-8 text-center text-sm text-muted-foreground">Загружаем движения...</div>
          : movements.isError ? <div role="alert" className="p-8 text-center text-sm text-destructive">{errorText(movements.error)}</div>
            : movements.data?.results.length === 0 ? <div className="p-12 text-center"><p className="font-medium">Движений пока нет</p><p className="mt-1 text-sm text-muted-foreground">Каждая приёмка, выдача и корректировка будет записана в журнал.</p></div>
              : <div className="overflow-x-auto"><table className="w-full min-w-[780px] text-left text-sm"><thead className="border-b border-border bg-muted/40 text-xs text-muted-foreground"><tr><th className="px-5 py-3 font-medium">Дата</th><th className="px-5 py-3 font-medium">Товар</th><th className="px-5 py-3 font-medium">Операция</th><th className="px-5 py-3 font-medium">Количество</th><th className="px-5 py-3 font-medium">Документ</th><th className="px-5 py-3 font-medium">Склад</th></tr></thead><tbody className="divide-y divide-border">{movements.data?.results.map((movement) => <tr key={movement.id}><td className="px-5 py-3.5">{new Date(movement.occurred_at).toLocaleString("ru-RU")}</td><td className="px-5 py-3.5"><div className="font-medium">{movement.product_name}</div><div className="text-xs text-muted-foreground">{movement.product_sku}</div></td><td className="px-5 py-3.5">{movementNames[movement.kind]}</td><td className="px-5 py-3.5">{movement.quantity}</td><td className="px-5 py-3.5">{movement.reference || "—"}</td><td className="px-5 py-3.5">{movement.source_warehouse_name || movement.destination_warehouse_name || "—"}</td></tr>)}</tbody></table></div>}
      </CardContent></Card>
      {movements.data && movements.data.count > 50 && <div className="flex items-center justify-between text-sm"><span className="text-muted-foreground">Всего движений: {movements.data.count}</span><div className="flex gap-2"><Button variant="outline" disabled={page <= 1} onClick={() => setPage((value) => value - 1)}>Назад</Button><span className="px-2 py-2">{page} / {pageCount}</span><Button variant="outline" disabled={page >= pageCount} onClick={() => setPage((value) => value + 1)}>Далее</Button></div></div>}
    </div>
  );
}
