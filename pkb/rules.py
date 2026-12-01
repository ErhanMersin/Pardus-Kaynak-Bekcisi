"""PKB kural motoru.

Toplayıcıdan gelen her snapshot'ı değerlendirir ve oluşan alarmları liste
olarak döndürür. Bildirim göndermez, eylem yapmaz; o kararı main.py verir.

Süreklilik: eşik duration_s boyunca aralıksız aşılırsa alarm verilir,
eşiğin altına inilirse sayaç sıfırlanır. Aynı süreç için cooldown_s
dolmadan tekrar alarm verilmez.
"""

from dataclasses import dataclass

# Ölçümler sabit aralıkla planlanır ama işletim sistemi süreci her turda
# birkaç milisaniye farklı geç uyandırır. Bu yüzden tam 15 sn olması gereken
# fark 14.9998 çıkabilir ve alarm bir tur kayar. Süre karşılaştırmalarında bu
# kadar tolerans tanınır; ölçüm aralığından çok küçük olduğu için alarm hiçbir
# zaman bir tur erken gelmez.
_TIME_TOLERANCE_S = 0.1


def _elapsed(start, now, duration):
    """start'tan bu yana en az duration saniye geçti mi? (zamanlayıcı toleransıyla)"""
    return now - start >= duration - _TIME_TOLERANCE_S


@dataclass(frozen=True)
class Alert:
    kind: str           # "cpu" veya "memory"
    pid: int | None     # CPU: alarmı veren süreç; bellek: en çok kullanan süreç (yoksa None)
    name: str | None    # süreç adı (bellekte aday yoksa None)
    value: float        # o anki ölçüm: CPU yüzdesi veya kullanılabilir MB
    threshold: float    # aşılan eşik
    since: float        # eşiğin aşılmaya başladığı zaman
    time: float         # alarmın verildiği zaman
    # Aşağıdakiler yalnızca bellek alarmında dolar:
    rss_mb: float | None = None        # en çok kullanan sürecin RSS'i
    count: int | None = None           # aynı adlı süreç sayısı (kendisi dahil)
    group_rss_mb: float | None = None  # aynı adlı süreçlerin toplam RSS'i


class RuleEngine:
    def __init__(self, cfg):
        self._cpu_threshold = cfg["cpu"]["threshold_percent"]
        self._cpu_duration = cfg["cpu"]["duration_s"]
        self._mem_min = cfg["memory"]["min_available_mb"]
        self._mem_duration = cfg["memory"]["duration_s"]
        self._cooldown = cfg["cooldown_s"]
        # set: her ölçümde her süreç için aranacak, set'te arama hızlıdır.
        self._whitelist = set(cfg["whitelist"])

        # Anahtar (pid, name): PID yeniden kullanılırsa yeni süreç
        # eski sürecin sayacını veya cooldown'unu devralmasın.
        self._cpu_since = {}        # (pid, name) -> eşiği aşmaya başladığı zaman
        self._cpu_last_alert = {}   # (pid, name) -> son alarm zamanı

        self._mem_since = None       # bellek eşiğin altına ne zaman indi
        self._mem_last_alert = None  # son bellek alarmı zamanı

        self._prev_time = None  # bir önceki snapshot'ın zamanı

    def evaluate(self, snapshot):
        """Bir snapshot'ı değerlendirir, bu ölçümde oluşan alarmları döndürür."""
        now = snapshot["time"]
        # cpu_percent, önceki snapshot'tan bu yana geçen aralığın ortalamasıdır.
        # Ortalama eşiği aşıyorsa yük o aralığın başından beri vardır; bu yüzden
        # CPU sayacı "now" yerine aralığın başından başlatılır. İlk snapshot'ta
        # önceki zaman yoktur (toplayıcı ilk turda zaten 0.0 verir).
        window_start = self._prev_time if self._prev_time is not None else now
        self._prev_time = now

        alerts = self._check_cpu(now, window_start, snapshot["processes"])
        mem_alert = self._check_memory(
            now, snapshot["mem_available_mb"], snapshot["processes"]
        )
        if mem_alert is not None:
            alerts.append(mem_alert)
        return alerts

    def _cooldown_over(self, last_alert, now):
        return last_alert is None or _elapsed(last_alert, now, self._cooldown)

    def _check_cpu(self, now, window_start, processes):
        alerts = []
        seen = set()
        for pid, info in processes.items():
            name = info["name"]
            if name in self._whitelist:
                continue
            key = (pid, name)
            seen.add(key)
            cpu = info["cpu_percent"]

            if cpu <= self._cpu_threshold:
                # Eşiğin altında (veya tam eşikte): sayaç sıfırlanır.
                self._cpu_since.pop(key, None)
                continue

            # setdefault: kayıt yoksa aralığın başını yazar, varsa eskisini döndürür.
            since = self._cpu_since.setdefault(key, window_start)
            if _elapsed(since, now, self._cpu_duration) and self._cooldown_over(
                self._cpu_last_alert.get(key), now
            ):
                self._cpu_last_alert[key] = now
                alerts.append(Alert("cpu", pid, name, cpu, self._cpu_threshold, since, now))

        self._forget_missing(seen)
        return alerts

    def _forget_missing(self, seen):
        """Artık görünmeyen süreçlerin kayıtlarını siler (bellek sızıntısını önler)."""
        for state in (self._cpu_since, self._cpu_last_alert):
            # list(): sözlük üzerinde dönerken ondan silmek hataya yol açar.
            for key in list(state):
                if key not in seen:
                    del state[key]

    def _check_memory(self, now, available_mb, processes):
        if available_mb >= self._mem_min:
            self._mem_since = None
            return None

        if self._mem_since is None:
            self._mem_since = now
        if _elapsed(self._mem_since, now, self._mem_duration) and self._cooldown_over(
            self._mem_last_alert, now
        ):
            self._mem_last_alert = now
            # En çok kullananı yalnızca alarm anında ararız, her turda değil.
            top = self._top_memory_process(processes) or (None,) * 5
            pid, name, rss_mb, count, group_rss_mb = top
            return Alert(
                "memory", pid, name, available_mb, self._mem_min, self._mem_since, now,
                rss_mb, count, group_rss_mb,
            )
        return None

    def _top_memory_process(self, processes):
        """RSS'i en büyük süreci bulur (beyaz liste hariç).

        Dönen değer: (pid, ad, RSS MB, aynı adlı süreç sayısı, aynı adlıların
        toplam MB'ı); aday yoksa None.

        Seçim tek tek süreçler üzerinden yapılır. Aynı programı çalıştıran
        süreçler paylaşılan belleği (program kodu, kütüphaneler) her biri ayrı
        sayar; grup toplamına göre seçmek asıl tüketiciyi gizleyebilir. Grup
        yalnızca ek bilgi olarak hesaplanır (ör. çok süreçli tarayıcılar için).
        """
        candidates = [
            (pid, info) for pid, info in processes.items()
            if info["name"] not in self._whitelist
        ]
        if not candidates:
            return None
        pid, info = max(candidates, key=lambda item: item[1]["rss_mb"])
        name = info["name"]
        same_name = [p["rss_mb"] for p in processes.values() if p["name"] == name]
        return pid, name, info["rss_mb"], len(same_name), sum(same_name)
