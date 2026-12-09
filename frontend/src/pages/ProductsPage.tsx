import { useMemo, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Archive, Pencil, Plus, Search, X } from "lucide-react";
import { toast } from "sonner";
import { Button } from "../components/ui/button";
import { Card, CardContent } from "../components/ui/card";
import {
  archiveProduct,
  createCategory,
  createProduct,
  getAllCategories,
  getProducts,
  getSuppliers,
  updateCategory,
  updateProduct,
  type BusinessRole,
  type Category,
  type CategoryInput,
  type Product,
  type ProductInput,
} from "../lib/api";

type ProductFormState = {
  sku: string;
  name: string;
  description: string;
  category: string;
  supplier: string;
  unit_price: string;
  purchase_price: string;
  currency: "UZS" | "USD";
  active: boolean;
  show_in_storefront: boolean;
  barcode: string;
  specifications: string;
  photos: File[];
  removeImageIds: number[];
};

const emptyForm: ProductFormState = {
  sku: "",
  name: "",
  description: "",
  category: "",
  supplier: "",
  unit_price: "",
  purchase_price: "",
  currency: "UZS",
  active: true,
  show_in_storefront: false,
  barcode: "",
  specifications: "",
  photos: [],
  removeImageIds: [],
};

const photoFormats = "image/jpeg,image/png,image/webp";

function validatePhotoSizes(files: File[]) {
  if (files.some((file) => file.size > 5 * 1024 * 1024)) {
    toast.error("Выберите фотографии до 5 МБ каждая.");
    return false;
  }
  return true;
}

function errorText(error: unknown) {
  return error instanceof Error ? error.message : "Не удалось выполнить операцию.";
}

function toInput(form: ProductFormState): ProductInput {
  const specifications: Record<string, string> = {};
  for (const row of form.specifications.split(/\r?\n/).filter(Boolean)) {
    const [key, ...parts] = row.split("=");
    if (!key.trim() || !parts.length) throw new Error("Характеристики указывайте в формате «Ключ=значение».");
    specifications[key.trim()] = parts.join("=").trim();
  }
  return {
    sku: form.sku.trim(),
    name: form.name.trim(),
    description: form.description,
    category: form.category ? Number(form.category) : null,
    supplier: form.supplier ? Number(form.supplier) : null,
    unit_price: form.unit_price,
    purchase_price: form.purchase_price || null,
    currency: form.currency,
    barcode: form.barcode.trim(),
    specifications,
    active: form.active,
    show_in_storefront: form.show_in_storefront,
    ...(form.removeImageIds.length ? { remove_image_ids: form.removeImageIds } : {}),
  };
}

export function ProductsPage({ role }: { role: BusinessRole }) {
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [searchText, setSearchText] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [activeFilter, setActiveFilter] = useState<"" | "true" | "false">("");
  const [ordering, setOrdering] = useState("name");
  const [formOpen, setFormOpen] = useState(false);
  const [selected, setSelected] = useState<Product | null>(null);
  const [form, setForm] = useState<ProductFormState>(emptyForm);
  const [categoryName, setCategoryName] = useState("");
  const [categoryParent, setCategoryParent] = useState("");
  const [categoryPhoto, setCategoryPhoto] = useState<File | null>(null);
  const [removeCategoryPhoto, setRemoveCategoryPhoto] = useState(false);
  const [editingCategory, setEditingCategory] = useState<Category | null>(null);
  const queryClient = useQueryClient();
  const canManage = role === "ADMIN" || role === "MANAGER";
  const products = useQuery({
    queryKey: ["products", page, searchText, categoryFilter, activeFilter, ordering],
    queryFn: () => getProducts(page, searchText, {
      category: categoryFilter ? Number(categoryFilter) : undefined,
      active: activeFilter || undefined,
      ordering,
    }),
  });
  const categories = useQuery({
    queryKey: ["categories"],
    queryFn: getAllCategories,
  });
  const suppliers = useQuery({
    queryKey: ["suppliers", "catalog"],
    queryFn: () => getSuppliers(),
    enabled: canManage,
  });
  const refresh = () => Promise.all([
    queryClient.invalidateQueries({ queryKey: ["products"] }),
    queryClient.invalidateQueries({ queryKey: ["categories"] }),
  ]);
  const create = useMutation({
    mutationFn: ({ input, photos }: { input: ProductInput; photos: File[] }) => createProduct(input, photos),
    onSuccess: async () => {
      await refresh();
      toast.success("Товар добавлен в каталог");
      setFormOpen(false);
      setForm(emptyForm);
    },
  });
  const update = useMutation({
    mutationFn: ({ id, input, photos }: { id: number; input: ProductInput; photos: File[] }) =>
      updateProduct(id, input, photos),
    onSuccess: async () => {
      await refresh();
      toast.success("Карточка товара обновлена");
      setFormOpen(false);
      setSelected(null);
    },
  });
  const archive = useMutation({
    mutationFn: archiveProduct,
    onSuccess: async () => {
      await refresh();
      toast.success("Товар архивирован");
    },
  });
  const saveCategory = useMutation({
    mutationFn: ({ id, input, photos }: { id?: number; input: CategoryInput; photos: File[] }) =>
      id === undefined ? createCategory(input, photos) : updateCategory(id, input, photos),
    onSuccess: async () => {
      await refresh();
      toast.success(editingCategory ? "Категория обновлена" : "Категория добавлена");
      selectCategory(null);
    },
  });
  const categoryOptions = useMemo(() => {
    const all = categories.data ?? [];
    const byId = new Map(all.map((category) => [category.id, category]));
    return all.map((category) => {
      const names = [category.name];
      const branch = new Set([category.id]);
      let parent = category.parent === null ? undefined : byId.get(category.parent);
      while (parent && !branch.has(parent.id)) {
        branch.add(parent.id);
        names.unshift(parent.name);
        parent = parent.parent === null ? undefined : byId.get(parent.parent);
      }
      return { category, branch, label: names.join(" / ") };
    }).sort((first, second) => first.label.localeCompare(second.label, "ru"));
  }, [categories.data]);
  const categoryMap = useMemo(
    () => new Map(categoryOptions.map(({ category, label }) => [category.id, label])),
    [categoryOptions],
  );
  const error = create.error ?? update.error ?? archive.error ?? saveCategory.error ?? categories.error;
  const busy = create.isPending || update.isPending;

  function openCreate() {
    setSelected(null);
    setForm(emptyForm);
    setFormOpen(true);
  }

  function openEdit(product: Product) {
    setSelected(product);
    setForm({
      sku: product.sku,
      name: product.name,
      description: product.description,
      category: product.category ? String(product.category) : "",
      supplier: product.supplier ? String(product.supplier) : "",
      unit_price: product.unit_price,
      purchase_price: product.purchase_price ?? "",
      currency: product.currency,
      active: product.active,
      show_in_storefront: product.show_in_storefront ?? false,
      barcode: product.barcode,
      specifications: Object.entries(product.specifications ?? {}).map(([key, value]) => `${key}=${value}`).join("\n"),
      photos: [],
      removeImageIds: [],
    });
    setFormOpen(true);
  }

  function submitProduct(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    try {
      const input = toInput(form);
      if (selected) update.mutate({ id: selected.id, input, photos: form.photos });
      else create.mutate({ input, photos: form.photos });
    } catch (error) {
      toast.error(errorText(error));
    }
  }

  function submitCategory(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    saveCategory.mutate({
      id: editingCategory?.id,
      input: {
        name: categoryName.trim(),
        description: editingCategory?.description ?? "",
        parent: categoryParent ? Number(categoryParent) : null,
        ...(removeCategoryPhoto ? { remove_photo: true } : {}),
      },
      photos: categoryPhoto ? [categoryPhoto] : [],
    });
  }

  function selectCategory(category: Category | null) {
    setEditingCategory(category);
    setCategoryName(category?.name ?? "");
    setCategoryParent(category?.parent == null ? "" : String(category.parent));
    setCategoryPhoto(null);
    setRemoveCategoryPhoto(false);
  }

  const savedImages = selected?.images.filter((image) => image.id === undefined || !form.removeImageIds.includes(image.id)) ?? [];
  const result = products.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div><h2 className="text-2xl font-semibold tracking-tight">Каталог товаров</h2><p className="mt-1.5 text-sm text-muted-foreground">Цены, характеристики, категории и текущие остатки.</p></div>
        {canManage && <Button onClick={openCreate}><Plus size={16} />Добавить товар</Button>}
      </div>
      {error && <div role="alert" className="rounded-lg border border-destructive/30 bg-destructive/5 px-4 py-3 text-sm text-destructive">{errorText(error)}</div>}
      <form className="flex flex-wrap gap-2" onSubmit={(event) => { event.preventDefault(); setPage(1); setSearchText(search); }}>
        <div className="flex h-10 max-w-lg flex-1 items-center gap-2 rounded-lg border border-border bg-card px-3"><Search size={16} className="text-muted-foreground" /><input aria-label="Поиск товаров" className="w-full bg-transparent text-sm outline-none" placeholder="Название, SKU или штрихкод" value={search} onChange={(event) => setSearch(event.target.value)} /></div>
        <Button type="submit" variant="outline">Найти</Button>
        <select aria-label="Фильтр по категории" className="form-input w-auto min-w-40" value={categoryFilter} onChange={(event) => { setCategoryFilter(event.target.value); setPage(1); }}><option value="">Все категории</option>{categoryOptions.map(({ category, label }) => <option key={category.id} value={category.id}>{label}</option>)}</select>
        <select aria-label="Фильтр по статусу" className="form-input w-auto min-w-36" value={activeFilter} onChange={(event) => { const value = event.target.value; setActiveFilter(value === "true" || value === "false" ? value : ""); setPage(1); }}><option value="">Все статусы</option><option value="true">Активные</option><option value="false">В архиве</option></select>
        <select aria-label="Сортировка товаров" className="form-input w-auto min-w-40" value={ordering} onChange={(event) => { setOrdering(event.target.value); setPage(1); }}><option value="name">По названию</option><option value="sku">По SKU</option><option value="unit_price">Цена: по возрастанию</option><option value="-unit_price">Цена: по убыванию</option></select>
      </form>

      {canManage && <Card><CardContent className="p-4">
        <h3 className="mb-3 font-semibold">Категории и подкатегории</h3>
        <form onSubmit={submitCategory}>
          <fieldset className="flex flex-wrap items-end gap-3" disabled={saveCategory.isPending || !categories.isSuccess}>
            <label className="min-w-[190px] text-sm">Действие<select className="form-input mt-1" value={editingCategory?.id ?? ""} onChange={(event) => selectCategory(categories.data?.find((item) => String(item.id) === event.target.value) ?? null)}><option value="">Создать категорию</option>{categoryOptions.map(({ category, label }) => <option key={category.id} value={category.id}>{label}</option>)}</select></label>
            <label className="min-w-[180px] flex-1 text-sm">Название категории<input required maxLength={120} className="form-input mt-1" value={categoryName} onChange={(event) => setCategoryName(event.target.value)} /></label>
            <label className="min-w-[190px] text-sm">Родительская категория<select className="form-input mt-1" value={categoryParent} onChange={(event) => setCategoryParent(event.target.value)}><option value="">Основная категория</option>{categoryOptions.filter(({ branch }) => !editingCategory || !branch.has(editingCategory.id)).map(({ category, label }) => <option key={category.id} value={category.id}>{label}</option>)}</select></label>
            <div className="w-full">
              <label className="block text-sm">Фото категории
                <input type="file" accept={photoFormats} className="form-input mt-1 max-w-sm" onChange={(event) => {
                  const files = Array.from(event.target.files ?? []);
                  if (files.length && validatePhotoSizes(files)) {
                    setCategoryPhoto(files[0]);
                    setRemoveCategoryPhoto(false);
                  }
                  event.target.value = "";
                }} />
              </label>
              {categoryPhoto ? <div className="mt-2 flex items-center gap-2 text-sm">
                <span className="break-all">{categoryPhoto.name}</span>
                <Button type="button" variant="ghost" size="sm" onClick={() => setCategoryPhoto(null)}>Убрать файл</Button>
              </div> : editingCategory?.photo_url && !removeCategoryPhoto && <div className="mt-2 flex items-center gap-2">
                <img src={editingCategory.photo_url} alt={editingCategory.name} className="h-12 w-12 rounded object-cover" />
                <Button type="button" variant="ghost" size="sm" onClick={() => setRemoveCategoryPhoto(true)}>Удалить фото</Button>
              </div>}
              {removeCategoryPhoto && <Button type="button" variant="ghost" size="sm" onClick={() => setRemoveCategoryPhoto(false)}>Вернуть фото</Button>}
            </div>
            <Button type="submit" variant="outline" disabled={!categoryName.trim()}>{editingCategory ? "Сохранить категорию" : "Добавить категорию"}</Button>
          </fieldset>
        </form>
      </CardContent></Card>}

      {formOpen && <Card><CardContent className="p-5">
        <div className="mb-4 flex items-center justify-between"><h3 className="font-semibold">{selected ? "Редактирование товара" : "Новая карточка товара"}</h3><Button variant="ghost" size="icon" aria-label="Закрыть форму товара" onClick={() => setFormOpen(false)}><X size={17} /></Button></div>
        <form className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3" onSubmit={submitProduct}>
          <label className="text-sm">SKU<input required maxLength={80} className="form-input mt-1" value={form.sku} onChange={(event) => setForm({ ...form, sku: event.target.value })} /></label>
          <label className="text-sm">Название<input required maxLength={200} className="form-input mt-1" value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} /></label>
          <label className="text-sm">Штрихкод<input maxLength={80} className="form-input mt-1" value={form.barcode} onChange={(event) => setForm({ ...form, barcode: event.target.value })} /></label>
          <label className="text-sm">Розничная цена<input required type="number" min="0" step="0.01" className="form-input mt-1" value={form.unit_price} onChange={(event) => setForm({ ...form, unit_price: event.target.value })} /></label>
          <label className="text-sm">Закупочная цена<input type="number" min="0" step="0.01" className="form-input mt-1" value={form.purchase_price} onChange={(event) => setForm({ ...form, purchase_price: event.target.value })} /></label>
          <label className="text-sm">Валюта<select className="form-input mt-1" value={form.currency} onChange={(event) => setForm({ ...form, currency: event.target.value as ProductFormState["currency"] })}><option value="UZS">UZS</option><option value="USD">USD</option></select></label>
          <label className="flex items-center gap-2 self-end pb-2 text-sm"><input type="checkbox" checked={form.active} onChange={(event) => setForm({ ...form, active: event.target.checked })} />Активный товар</label>
          <label className="flex items-center gap-2 self-end pb-2 text-sm"><input type="checkbox" checked={form.show_in_storefront} onChange={(event) => setForm({ ...form, show_in_storefront: event.target.checked })} />Показывать на сайте</label>
          <label className="text-sm">Категория<select className="form-input mt-1" value={form.category} onChange={(event) => setForm({ ...form, category: event.target.value })}><option value="">Без категории</option>{categoryOptions.map(({ category, label }) => <option key={category.id} value={category.id}>{label}</option>)}</select></label>
          <label className="text-sm">Поставщик<select className="form-input mt-1" value={form.supplier} onChange={(event) => setForm({ ...form, supplier: event.target.value })}><option value="">Не указан</option>{suppliers.data?.results.map((supplier) => <option key={supplier.id} value={supplier.id}>{supplier.name}</option>)}</select></label>
          <label className="text-sm lg:col-span-3">Описание<textarea className="form-input mt-1 min-h-20 py-2" value={form.description} onChange={(event) => setForm({ ...form, description: event.target.value })} /></label>
          <label className="text-sm">Характеристики (строка Ключ=значение)<textarea aria-label="Характеристики товара" className="form-input mt-1 min-h-20 py-2" value={form.specifications} onChange={(event) => setForm({ ...form, specifications: event.target.value })} /></label>
          <div className="lg:col-span-3">
            <label className="block text-sm">Фотографии товара
              <input type="file" multiple accept={photoFormats} className="form-input mt-1 max-w-sm" onChange={(event) => {
                const files = Array.from(event.target.files ?? []);
                event.target.value = "";
                if (!files.length || !validatePhotoSizes(files)) return;
                if (files.length + savedImages.length + form.photos.length > 8) {
                  toast.error("Для товара можно выбрать до 8 фотографий.");
                  return;
                }
                setForm({ ...form, photos: [...form.photos, ...files] });
              }} />
            </label>
            <p className="mt-1 text-xs text-muted-foreground">JPG, PNG или WebP. До 8 фотографий, до 5 МБ каждая.</p>
            <div className="mt-2 flex flex-wrap gap-2">
              {savedImages.map((image, index) => <div key={image.id ?? index} className="flex items-center gap-1 rounded border p-1">
                <img src={image.image_url} alt={image.alt_text || form.name} className="h-12 w-12 rounded object-cover" />
                {image.id !== undefined && <Button type="button" variant="ghost" size="icon" aria-label={`Удалить фото ${index + 1}`}
                  onClick={() => setForm({ ...form, removeImageIds: [...form.removeImageIds, image.id!] })}><X size={16} /></Button>}
              </div>)}
              {form.photos.map((file, index) => <div key={index} className="flex max-w-full items-center gap-1 rounded border px-2 text-sm">
                <span className="break-all">{file.name}</span>
                <Button type="button" variant="ghost" size="icon" aria-label={`Убрать файл ${file.name}`}
                  onClick={() => setForm({ ...form, photos: form.photos.filter((_, i) => index !== i) })}><X size={16} /></Button>
              </div>)}
            </div>
            {form.removeImageIds.length > 0 && <Button type="button" variant="ghost" size="sm" onClick={() =>
              setForm({ ...form, removeImageIds: [] })}>Вернуть удалённые фото</Button>}
          </div>
          <div className="flex items-end gap-2"><Button type="submit" disabled={busy}>{busy ? "Сохранение..." : "Сохранить товар"}</Button><Button type="button" variant="outline" onClick={() => setFormOpen(false)}>Отмена</Button></div>
        </form>
      </CardContent></Card>}

      <Card><CardContent className="p-0">
        {products.isPending ? <div className="p-8 text-center text-sm text-muted-foreground">Загружаем каталог...</div>
          : products.isError ? <div role="alert" className="p-8 text-center"><p className="text-sm text-destructive">{errorText(products.error)}</p><Button variant="outline" className="mt-4" onClick={() => void products.refetch()}>Повторить</Button></div>
            : result?.results.length === 0 ? <div className="p-12 text-center"><p className="font-medium">Товары не найдены</p><p className="mt-1 text-sm text-muted-foreground">Каталог пуст или поиск не дал результатов.</p></div>
              : <div className="overflow-x-auto"><table className="w-full min-w-[900px] text-left text-sm">
                <thead className="border-b border-border bg-muted/40 text-xs text-muted-foreground"><tr><th className="px-5 py-3 font-medium">Товар</th><th className="px-5 py-3 font-medium">Категория</th><th className="px-5 py-3 font-medium">Цена</th><th className="px-5 py-3 font-medium">Остаток</th><th className="px-5 py-3 font-medium">Статус</th><th className="px-5 py-3 text-right font-medium">Действия</th></tr></thead>
                <tbody className="divide-y divide-border">{result?.results.map((product) => <tr key={product.id} className="hover:bg-muted/20">
                  <td className="px-5 py-3.5"><div className="font-medium">{product.name}</div><div className="text-xs text-muted-foreground">{product.sku}{product.barcode ? ` · ${product.barcode}` : ""}</div></td><td className="px-5 py-3.5">{product.category ? categoryMap.get(product.category) ?? "—" : "—"}</td><td className="px-5 py-3.5">{Number(product.unit_price).toLocaleString("ru-RU")} {product.currency}</td><td className="px-5 py-3.5">{product.available_stock}</td><td className="px-5 py-3.5"><span className={product.active ? "text-emerald-700 dark:text-emerald-400" : "text-muted-foreground"}>{product.active ? "Активен" : "В архиве"}</span></td>
                  <td className="px-5 py-3.5 text-right"><div className="inline-flex gap-1">{canManage && <><Button variant="ghost" size="icon" aria-label={`Изменить ${product.name}`} onClick={() => openEdit(product)}><Pencil size={15} /></Button>{product.active && <Button variant="ghost" size="icon" aria-label={`Архивировать ${product.name}`} onClick={() => { if (window.confirm(`Архивировать товар «${product.name}»?`)) archive.mutate(product.id); }}><Archive size={15} /></Button>}</>}</div></td>
                </tr>)}</tbody>
              </table></div>}
      </CardContent></Card>
      {result && result.count > 0 && <div className="flex items-center justify-between gap-3 text-sm">
        <span className="text-muted-foreground">Всего товаров: {result.count}</span>
        <div className="flex items-center gap-2"><Button variant="outline" disabled={!result.previous || products.isFetching} onClick={() => setPage((value) => Math.max(1, value - 1))}>Назад</Button><span>{page}</span><Button variant="outline" disabled={!result.next || products.isFetching} onClick={() => setPage((value) => value + 1)}>Далее</Button></div>
      </div>}
    </div>
  );
}
