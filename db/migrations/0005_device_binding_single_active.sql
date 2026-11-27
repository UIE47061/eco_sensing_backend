-- context doc v33 §4.4.2「一次綁定、長期常駐、雙向可解除」:一台裝置同一時間至多一筆 active 綁定。
--   * 應用層:端點② 建立新綁定前先撤銷同 device_id 的 active 綁定(modules/eco_agent/router.py bind_device)
--   * DB 層(本檔):partial unique index 兜底,擋下並發重綁造成的第二筆 active
-- 套用前先把既有重複的 active 綁定收斂為「每台裝置只留 bound_at 最新的一筆」,否則建 index 會失敗。
-- Idempotent: safe to re-run.

with ranked as (
  select id,
         row_number() over (partition by device_id order by bound_at desc, created_at desc) as rn
  from public.device_binding
  where status = 'active'
)
update public.device_binding b
set status = 'revoked',
    revoked_at = coalesce(b.revoked_at, now()),
    updated_at = now()
from ranked r
where b.id = r.id
  and r.rn > 1;

create unique index if not exists uq_device_binding_active_device on public.device_binding (device_id)
  where status = 'active';
