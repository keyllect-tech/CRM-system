import { useState, type FormEvent, type ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Pencil, Plus, UserRoundX, X } from "lucide-react";
import { toast } from "sonner";
import { Button } from "../components/ui/button";
import { Card, CardContent } from "../components/ui/card";
import {
  createEmployee,
  deactivateEmployee,
  getEmployees,
  updateEmployee,
  type BusinessRole,
  type Employee,
  type EmployeeInput,
  type EmployeeUpdate,
} from "../lib/api";

type EmployeeForm = {
  username: string;
  first_name: string;
  last_name: string;
  email: string;
  password: string;
  role: BusinessRole;
  is_active: boolean;
};

const emptyForm: EmployeeForm = {
  username: "",
  first_name: "",
  last_name: "",
  email: "",
  password: "",
  role: "CASHIER",
  is_active: true,
};

const roles: { value: BusinessRole; label: string }[] = [
  { value: "ADMIN", label: "Администратор" },
  { value: "MANAGER", label: "Менеджер" },
  { value: "CASHIER", label: "Кассир" },
  { value: "STOREKEEPER", label: "Кладовщик" },
];

function roleName(role: BusinessRole) {
  return roles.find((item) => item.value === role)?.label ?? role;
}

function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : "Не удалось выполнить операцию.";
}

export function EmployeesPage({ currentUserId }: { currentUserId: number }) {
  const [page, setPage] = useState(1);
  const [dialog, setDialog] = useState<"create" | "edit" | null>(null);
  const [selectedEmployee, setSelectedEmployee] = useState<Employee | null>(null);
  const [form, setForm] = useState<EmployeeForm>(emptyForm);
  const queryClient = useQueryClient();
  const employeesQuery = useQuery({
    queryKey: ["employees", page],
    queryFn: () => getEmployees(page),
  });

  const refreshEmployees = () => queryClient.invalidateQueries({ queryKey: ["employees"] });
  const createMutation = useMutation({
    mutationFn: createEmployee,
    onSuccess: async () => {
      await refreshEmployees();
      toast.success("Сотрудник добавлен");
      setDialog(null);
      setForm(emptyForm);
      setPage(1);
    },
  });
  const updateMutation = useMutation({
    mutationFn: ({ id, input }: { id: number; input: EmployeeUpdate }) => updateEmployee(id, input),
    onSuccess: async () => {
      await refreshEmployees();
      toast.success("Данные сотрудника обновлены");
      setDialog(null);
      setSelectedEmployee(null);
    },
  });
  const deactivateMutation = useMutation({
    mutationFn: deactivateEmployee,
    onSuccess: async () => {
      await refreshEmployees();
      toast.success("Доступ сотрудника деактивирован");
    },
  });

  function openCreateDialog() {
    setSelectedEmployee(null);
    setForm(emptyForm);
    setDialog("create");
  }

  function openEditDialog(employee: Employee) {
    setSelectedEmployee(employee);
    setForm({
      username: employee.username,
      first_name: employee.first_name,
      last_name: employee.last_name,
      email: employee.email,
      password: "",
      role: employee.role,
      is_active: employee.is_active,
    });
    setDialog("edit");
  }

  function closeDialog() {
    if (createMutation.isPending || updateMutation.isPending) return;
    setDialog(null);
    setSelectedEmployee(null);
  }

  function submitForm(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (dialog === "create") {
      const { username, first_name, last_name, email, password, role } = form;
      createMutation.mutate({ username, first_name, last_name, email, password, role } satisfies EmployeeInput);
      return;
    }
    if (!selectedEmployee) return;
    const input: EmployeeUpdate = {
      first_name: form.first_name,
      last_name: form.last_name,
      email: form.email,
    };
    if (selectedEmployee.user_id !== currentUserId) {
      input.role = form.role;
      input.is_active = form.is_active;
    }
    updateMutation.mutate({ id: selectedEmployee.id, input });
  }

  function requestDeactivation(employee: Employee) {
    if (employee.user_id === currentUserId || !employee.is_active) return;
    const name = [employee.first_name, employee.last_name].filter(Boolean).join(" ") || employee.username;
    if (window.confirm(`Деактивировать учётную запись сотрудника «${name}»?`)) {
      deactivateMutation.mutate(employee.id);
    }
  }

  const result = employeesQuery.data;
  const pageCount = Math.max(1, Math.ceil((result?.count ?? 0) / 50));
  const mutationError = createMutation.error ?? updateMutation.error ?? deactivateMutation.error;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 className="text-2xl font-semibold tracking-tight">Сотрудники</h2>
          <p className="mt-1.5 text-sm text-muted-foreground">Учётные записи команды и назначенные роли доступа.</p>
        </div>
        <Button onClick={openCreateDialog}><Plus size={16} />Добавить сотрудника</Button>
      </div>

      {mutationError && (
        <div role="alert" className="rounded-lg border border-destructive/30 bg-destructive/5 px-4 py-3 text-sm text-destructive">
          {errorMessage(mutationError)}
        </div>
      )}

      <Card>
        <CardContent className="p-0">
          {employeesQuery.isPending ? (
            <div className="p-8 text-center text-sm text-muted-foreground">Загружаем сотрудников...</div>
          ) : employeesQuery.isError ? (
            <div role="alert" className="p-8 text-center">
              <p className="text-sm text-destructive">{errorMessage(employeesQuery.error)}</p>
              <Button variant="outline" className="mt-4" onClick={() => void employeesQuery.refetch()}>Повторить</Button>
            </div>
          ) : result?.results.length === 0 ? (
            <div className="p-12 text-center">
              <p className="font-medium">Сотрудников пока нет</p>
              <p className="mt-1 text-sm text-muted-foreground">Добавьте первую учётную запись команды.</p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[760px] text-left text-sm">
                <thead className="border-b border-border bg-muted/40 text-xs text-muted-foreground">
                  <tr>
                    <th className="px-5 py-3 font-medium">Сотрудник</th>
                    <th className="px-5 py-3 font-medium">Логин</th>
                    <th className="px-5 py-3 font-medium">Роль</th>
                    <th className="px-5 py-3 font-medium">Статус</th>
                    <th className="px-5 py-3 font-medium">Добавлен</th>
                    <th className="px-5 py-3 text-right font-medium">Действия</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {result?.results.map((employee) => (
                    <tr key={employee.id} className="hover:bg-muted/20">
                      <td className="px-5 py-3.5">
                        <div className="font-medium">{[employee.first_name, employee.last_name].filter(Boolean).join(" ") || "—"}</div>
                        <div className="mt-0.5 text-xs text-muted-foreground">{employee.email || "Email не указан"}</div>
                      </td>
                      <td className="px-5 py-3.5">{employee.username}</td>
                      <td className="px-5 py-3.5">{roleName(employee.role)}</td>
                      <td className="px-5 py-3.5">
                        <span className={`rounded-full px-2.5 py-1 text-xs font-medium ${employee.is_active ? "bg-emerald-500/10 text-emerald-700 dark:text-emerald-300" : "bg-muted text-muted-foreground"}`}>
                          {employee.is_active ? "Активен" : "Деактивирован"}
                        </span>
                      </td>
                      <td className="px-5 py-3.5 text-muted-foreground">
                        {new Intl.DateTimeFormat("ru-RU", { dateStyle: "medium" }).format(new Date(employee.created_at))}
                      </td>
                      <td className="px-5 py-3.5">
                        <div className="flex justify-end gap-1">
                          <Button variant="ghost" size="icon" aria-label={`Редактировать ${employee.username}`} onClick={() => openEditDialog(employee)}>
                            <Pencil size={16} />
                          </Button>
                          {employee.is_active && employee.user_id !== currentUserId && (
                            <Button
                              variant="ghost"
                              size="icon"
                              aria-label={`Деактивировать ${employee.username}`}
                              disabled={deactivateMutation.isPending}
                              onClick={() => requestDeactivation(employee)}
                            >
                              <UserRoundX size={16} />
                            </Button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>

      {result && result.count > 50 && (
        <div className="flex items-center justify-between text-sm text-muted-foreground">
          <span>{result.count} сотрудников · страница {page} из {pageCount}</span>
          <div className="flex gap-2">
            <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => setPage((value) => value - 1)}>Назад</Button>
            <Button variant="outline" size="sm" disabled={page >= pageCount} onClick={() => setPage((value) => value + 1)}>Далее</Button>
          </div>
        </div>
      )}

      {dialog && (
        <div className="fixed inset-0 z-50 grid place-items-center overflow-y-auto bg-slate-950/45 p-4" role="presentation" onMouseDown={(event) => {
          if (event.target === event.currentTarget) closeDialog();
        }}>
          <section role="dialog" aria-modal="true" aria-labelledby="employee-dialog-title" className="w-full max-w-xl rounded-xl border border-border bg-card p-6 shadow-xl">
            <div className="mb-5 flex items-center justify-between">
              <div>
                <h3 id="employee-dialog-title" className="text-lg font-semibold">{dialog === "create" ? "Добавить сотрудника" : "Редактировать сотрудника"}</h3>
                <p className="mt-1 text-sm text-muted-foreground">Доступ будет предоставлен к данным StorePCShop согласно роли.</p>
              </div>
              <Button variant="ghost" size="icon" aria-label="Закрыть" onClick={closeDialog}><X size={18} /></Button>
            </div>
            <form className="space-y-4" onSubmit={submitForm}>
              {dialog === "create" && (
                <Field label="Логин" required>
                  <input required autoComplete="username" value={form.username} onChange={(event) => setForm({ ...form, username: event.target.value })} className="form-input" />
                </Field>
              )}
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="Имя">
                  <input value={form.first_name} onChange={(event) => setForm({ ...form, first_name: event.target.value })} className="form-input" />
                </Field>
                <Field label="Фамилия">
                  <input value={form.last_name} onChange={(event) => setForm({ ...form, last_name: event.target.value })} className="form-input" />
                </Field>
              </div>
              <Field label="Email">
                <input type="email" value={form.email} onChange={(event) => setForm({ ...form, email: event.target.value })} className="form-input" />
              </Field>
              {dialog === "create" && (
                <Field label="Пароль" required>
                  <input required type="password" minLength={8} autoComplete="new-password" value={form.password} onChange={(event) => setForm({ ...form, password: event.target.value })} className="form-input" />
                </Field>
              )}
              <Field label="Роль">
                <select
                  value={form.role}
                  disabled={dialog === "edit" && selectedEmployee?.user_id === currentUserId}
                  onChange={(event) => setForm({ ...form, role: event.target.value as BusinessRole })}
                  className="form-input"
                >
                  {roles.map((role) => <option key={role.value} value={role.value}>{role.label}</option>)}
                </select>
              </Field>
              {dialog === "edit" && (
                <label className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={form.is_active}
                    disabled={selectedEmployee?.user_id === currentUserId}
                    onChange={(event) => setForm({ ...form, is_active: event.target.checked })}
                    className="h-4 w-4 accent-primary"
                  />
                  Учётная запись активна
                </label>
              )}
              <div className="flex justify-end gap-2 pt-2">
                <Button type="button" variant="outline" onClick={closeDialog}>Отмена</Button>
                <Button type="submit" disabled={createMutation.isPending || updateMutation.isPending}>
                  {createMutation.isPending || updateMutation.isPending ? "Сохраняем..." : "Сохранить"}
                </Button>
              </div>
            </form>
          </section>
        </div>
      )}
    </div>
  );
}

function Field({
  label,
  required = false,
  children,
}: {
  label: string;
  required?: boolean;
  children: ReactNode;
}) {
  return (
    <label className="block space-y-1.5 text-sm font-medium">
      <span>{label}{required && <span className="ml-1 text-destructive">*</span>}</span>
      {children}
    </label>
  );
}
