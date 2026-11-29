import { useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { useLocation, useNavigate } from "react-router-dom";
import { z } from "zod";
import { ArrowRight, Eye, EyeOff, LockKeyhole, MonitorCog } from "lucide-react";
import { toast } from "sonner";
import { Button } from "../components/ui/button";
import { signIn } from "../lib/api";

const schema = z.object({
  username: z.string().min(1, "Введите имя пользователя"),
  password: z.string().min(1, "Введите пароль"),
});
type LoginValues = z.infer<typeof schema>;

export function LoginPage() {
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const navigate = useNavigate();
  const location = useLocation();
  const form = useForm<LoginValues>({ resolver: zodResolver(schema), defaultValues: { username: "", password: "" } });

  async function onSubmit(values: LoginValues) {
    setSubmitting(true);
    try {
      await signIn(values.username, values.password);
      navigate(location.state?.from?.pathname ?? "/", { replace: true });
    } catch (error) {
      toast.error("Не удалось войти", { description: error instanceof Error ? error.message : "Проверьте подключение к серверу." });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="grid min-h-screen bg-background lg:grid-cols-[1fr_0.9fr]">
      <section className="relative hidden overflow-hidden bg-slate-950 p-12 text-white lg:flex lg:flex-col lg:justify-between xl:p-16">
        <div className="absolute -left-32 top-1/4 h-96 w-96 rounded-full bg-indigo-600/25 blur-3xl" />
        <div className="absolute -right-32 bottom-0 h-96 w-96 rounded-full bg-sky-500/20 blur-3xl" />
        <div className="relative flex items-center gap-3">
          <div className="grid h-11 w-11 place-items-center rounded-xl bg-white/10"><MonitorCog size={23} /></div>
          <span className="text-sm font-semibold tracking-wide">StorePCShop CRM</span>
        </div>
        <div className="relative max-w-xl">
          <p className="mb-5 text-xs font-semibold uppercase tracking-[0.2em] text-sky-300">Управляйте с уверенностью</p>
          <h1 className="text-4xl font-semibold leading-tight tracking-tight xl:text-5xl">Весь бизнес —<br />в одном месте.</h1>
          <p className="mt-5 max-w-md text-base leading-7 text-slate-300">Клиенты, продажи и склад магазина StorePCShop.uz — в одной удобной системе.</p>
          <div className="mt-10 flex items-center gap-3">
            <div className="flex -space-x-2">{["А", "М", "С"].map((item, index) => <span key={item} className={`grid h-9 w-9 place-items-center rounded-full border-2 border-slate-950 text-xs font-semibold text-white ${["bg-indigo-500", "bg-sky-600", "bg-emerald-600"][index]}`}>{item}</span>)}</div>
            <p className="text-xs text-slate-300">Создано для команды StorePCShop</p>
          </div>
        </div>
        <p className="relative text-xs text-slate-500">© {new Date().getFullYear()} StorePCShop. Все права защищены.</p>
      </section>
      <section className="flex items-center justify-center px-6 py-12">
        <div className="w-full max-w-[390px]">
          <div className="mb-10 flex items-center gap-3 lg:hidden">
            <span className="grid h-10 w-10 place-items-center rounded-xl bg-primary text-white"><MonitorCog size={21} /></span>
            <span className="text-sm font-bold">StorePCShop CRM</span>
          </div>
          <div className="mb-8">
            <div className="mb-5 grid h-12 w-12 place-items-center rounded-xl bg-primary/10 text-primary"><LockKeyhole size={22} /></div>
            <h2 className="text-2xl font-semibold tracking-tight">С возвращением</h2>
            <p className="mt-2 text-sm text-muted-foreground">Введите данные вашей учётной записи, чтобы продолжить.</p>
          </div>
          <form className="space-y-5" onSubmit={form.handleSubmit(onSubmit)}>
            <div>
              <label htmlFor="username" className="mb-2 block text-sm font-medium">Имя пользователя</label>
              <input id="username" autoComplete="username" {...form.register("username")} placeholder="Введите имя пользователя" className="h-11 w-full rounded-lg border border-border bg-card px-3.5 text-sm outline-none transition focus:border-primary focus:ring-2 focus:ring-primary/15" />
              {form.formState.errors.username && <p className="mt-1.5 text-xs text-destructive">{form.formState.errors.username.message}</p>}
            </div>
            <div>
              <div className="mb-2 flex items-center justify-between"><label htmlFor="password" className="text-sm font-medium">Пароль</label><button type="button" className="text-xs font-medium text-primary hover:underline" onClick={() => toast.info("Обратитесь к администратору для сброса пароля.")}>Забыли пароль?</button></div>
              <div className="relative">
                <input id="password" type={showPassword ? "text" : "password"} autoComplete="current-password" {...form.register("password")} placeholder="Введите пароль" className="h-11 w-full rounded-lg border border-border bg-card px-3.5 pr-11 text-sm outline-none transition focus:border-primary focus:ring-2 focus:ring-primary/15" />
                <button type="button" aria-label={showPassword ? "Скрыть пароль" : "Показать пароль"} onClick={() => setShowPassword((value) => !value)} className="absolute right-3 top-1/2 -translate-y-1/2 text-muted-foreground"><Eye size={17} className={showPassword ? "hidden" : ""} /><EyeOff size={17} className={showPassword ? "" : "hidden"} /></button>
              </div>
              {form.formState.errors.password && <p className="mt-1.5 text-xs text-destructive">{form.formState.errors.password.message}</p>}
            </div>
            <Button className="h-11 w-full" disabled={submitting}>{submitting ? "Входим..." : <>Войти в систему <ArrowRight size={16} /></>}</Button>
          </form>
          <p className="mt-8 text-center text-xs leading-5 text-muted-foreground">Возникли трудности со входом? Свяжитесь с администратором.</p>
          <p className="mt-14 text-center text-[11px] text-muted-foreground lg:hidden">© {new Date().getFullYear()} StorePCShop.uz</p>
        </div>
      </section>
    </main>
  );
}
