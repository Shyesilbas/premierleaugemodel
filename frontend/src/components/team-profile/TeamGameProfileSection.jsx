import { Activity, RotateCw, Users } from 'lucide-react';
import { Badge } from '../common/Badge';
import { Button } from '../common/Button';
import { Card } from '../common/Card';
import EmptyState from '../common/EmptyState';
import Skeleton from '../common/Skeleton';
import { SegmentedControl, Tabs } from '../common/Tabs';
import PlayerAvatar from '../PlayerAvatar';
import { getPositionLabel } from './teamProfileUtils';
import TeamTacticalMetric, { LOW_SAMPLE_MATCHES } from './TeamTacticalMetric';

export default function TeamGameProfileSection({
  activeTeamTab,
  isProfileCached,
  handleManualRefresh,
  isRefreshing,
  tacticalProfile,
  activeTacticalTab,
  setActiveTacticalTab,
  tacticalVenue = 'all',
  setTacticalVenue,
  tacticalTabs,
  activeTab,
  scenariosLoading,
  scenarioProfile,
  formatNumber,
  tacticsLoading,
  attackersLoading,
  attackingLeaders,
  onSelectPlayer,
}) {
  // A league whose feed lacks a metric (zone and PPDA data exist for the PL only) never counted it: no card, and a
  // category without any such metric is not offered.
  // the other leagues' feeds name no shot assists (key passes): their leaders are rated on shots, assists and goals
  const hasShotAssists = attackingLeaders?.has_shot_assists !== false;
  const hasMetricData = key => !tacticalProfile?.metrics || (tacticalProfile.metrics[key]?.matches ?? 0) > 0;
  const visibleTabs = tacticalTabs.filter(tab => !tab.keys?.length || tab.keys.some(hasMetricData));

  const compareWithLeague = key => {
    const metric = tacticalProfile?.metrics?.[key];
    if (metric?.value == null || metric?.difference == null) return null;
    const difference = Number(metric.difference);
    const label = metric.label.toLocaleLowerCase('tr-TR');
    const tolerance = 0.5 * 10 ** -(metric.decimals ?? 1);
    if (Math.abs(difference) < tolerance) return `${label} diğer takımların ortalamasına yakın`;
    const amount = Math.abs(difference).toLocaleString('tr-TR', {
      minimumFractionDigits: metric.decimals ?? 1,
      maximumFractionDigits: metric.decimals ?? 1,
    });
    if (metric.unit === 'PPDA') {
      return `PPDA diğer takımların ortalamasından ${amount}  ${difference < 0 ? 'düşük (daha yoğun pres göstergesi)' : 'yüksek (daha düşük pres yoğunluğu göstergesi)'}`;
    }
    if (metric.unit === '%') {
      return `${label}, diğer takımların ortalamasından ${amount} yüzde puan ${difference > 0 ? 'yüksek' : 'düşük'}`;
    }
    return `${label}, diğer takımların ortalamasından ${metric.unit}  ${amount}  ${difference > 0 ? 'fazla' : 'az'}`;
  };

  const TAB_NOTES = {
    general: 'Bu ölçüler topu ne kadar tuttuğunu ve pasların ne kadarının ileri bölgeye yöneldiğini anlatır; tek başına hücum başarısı veya maç sonucu göstermez.',
    attack: 'Son bölgeye giriş ve ceza sahası erişimi hücum alanına ulaşmayı, şut sayısı üretim hacmini gösterir. xG şutların konum ve türüne göre kalitesini hesaba katar; yine de gerçek golü garanti etmez.',
    passing: 'İsabet kartları başarılı pasların tüm denemelere oranını gösterir; hedef oyuncuyu, pasın saha içindeki noktasını veya oluşan fırsatın kalitesini göstermez.',
    'set-pieces': 'Bu ölçüler korner hacmini ve tercihini anlatır; ceza sahasına gönderilen topların isabetini veya oluşturduğu şut ve gol sayısını göstermez.',
    defense: 'İzin verilen şut ve xGA rakibin ürettiği tehlikeyi, ceza sahası içi payı şutların nereden geldiğini gösterir. PPDA düşükse baskı yoğundur; top kazanımları topun nerede geri alındığını anlatır.',
    losses: 'Maç başı kayıp sayısı topa sahip olan takımda doğal olarak artar. 100 dokunuş başına oran bu hacmi dengeler; ikisi birlikte okunmalıdır.',
    discipline: 'Faul ve kart sayıları oyun biçiminden ve hakem eğiliminden etkilenir; tek başına savunma kalitesini göstermez.',
  };

  const teamComment = () => {
    const name = tacticalProfile?.team_name || 'Takım';
    if (activeTacticalTab !== 'game-state') {
      // Surface the metrics that sit farthest from the middle of the league.
      const highlights = (activeTab?.keys || [])
        .map(key => ({ metric: tacticalProfile?.metrics?.[key], text: compareWithLeague(key) }))
        .filter(item => item.text)
        .sort((a, b) => Math.abs((b.metric.percentile ?? 50) - 50) - Math.abs((a.metric.percentile ?? 50) - 50))
        .slice(0, 3);
      if (!highlights.length) return 'Karşılaştırmalı yorum için henüz yeterli veri yok.';
      return `${name} için öne çıkanlar: ${highlights.map(item => item.text).join('; ')}.`;
    }

    const stateNames = { level: 'skor eşitken', leading: 'öndeyken', trailing: 'gerideyken' };
    const candidates = Object.entries(scenarioProfile?.states || {}).flatMap(([stateKey, state]) => (
      ['shots', 'corners'].map(type => {
        const rateKey = `${type}_per_90`;
        const averageKey = `${rateKey}_league_average`;
        if (!state?.[`${rateKey}_qualified`] || state[rateKey] == null || state[averageKey] == null) return null;
        return {
          state: stateNames[stateKey],
          label: type === 'shots' ? 'şut' : 'korner',
          difference: Number(state[rateKey]) - Number(state[averageKey]),
        };
      }).filter(Boolean)
    ));
    if (!candidates.length) return 'Skor durumlarına göre yorum için en az 90 dakikalık karşılaştırılabilir örnek gerekir.';
    const strongest = candidates.reduce((best, candidate) => (
      Math.abs(candidate.difference) > Math.abs(best.difference) ? candidate : best
    ));
    const direction = strongest.difference > 0.05 ? 'yüksek' : strongest.difference < -0.05 ? 'düşük' : 'yakın';
    const delta = Math.abs(strongest.difference);
    const comparison = direction === 'yakın'
      ? 'lig ortalamasına yakın'
      : `lig ortalamasından ${formatNumber ? formatNumber(delta) : Number(delta).toFixed(1)} / 90 dakika daha ${direction}`;
    return `${name}  ${strongest.state}  ${strongest.label} temposunda ${comparison}. Bu, ilgili skor durumundaki aksiyon hacmini gösterir; skor değişikliğinin nedeni olduğunu kanıtlamaz.`;
  };

  return (
    <>
      {activeTeamTab === 'profile' && (
        <section aria-labelledby="team-game-profile-title" className="space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-3">
          <div>
            <h2 id="team-game-profile-title" className="text-lg font-semibold text-text-primary">Takım oyun profili</h2>
            <p className="text-sm text-text-tertiary">
              Değerler seçili dönem ve aynı dönem lig ortalamasıyla karşılaştırılır.
              {tacticalProfile?.matches > 0 && activeTacticalTab !== 'game-state' && (
                <span className="tabular-nums"> {tacticalProfile.matches} maç.</span>
              )}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 shrink-0">
            {activeTacticalTab !== 'game-state' && setTacticalVenue && (
              <SegmentedControl
                ariaLabel="Saha filtresi"
                value={tacticalVenue}
                onChange={setTacticalVenue}
                items={[
                  { id: 'all', label: 'Tümü' },
                  { id: 'home', label: 'İç saha' },
                  { id: 'away', label: 'Deplasman' },
                ]}
              />
            )}
            {isProfileCached && (
              <Badge variant="success" dot title={isProfileCached.nextMatchLabel || 'Sonraki maça kadar önbellekte saklanır'}>
                <span className="hidden sm:inline">
                  {isProfileCached.isPermanent ? 'Kalıcı sezon verisi' : (isProfileCached.nextMatchLabel || 'Sonraki maça kadar güncel')}
                </span>
                <span className="sm:hidden">Önbellekte</span>
              </Badge>
            )}
            <Button
              variant="ghost"
              size="sm"
              onClick={handleManualRefresh}
              disabled={isRefreshing}
              title="Sunucudan en güncel veriyi çek ve önbelleği yenile"
              leftIcon={<RotateCw className={`h-4 w-4 ${isRefreshing ? 'animate-spin' : ''}`} strokeWidth={1.5} aria-hidden="true" />}
            >
              {isRefreshing ? 'Yenileniyor' : 'Yenile'}
            </Button>
          </div>
        </div>

        <Tabs
          items={visibleTabs.map(tab => ({ id: tab.id, label: tab.label }))}
          activeKey={activeTacticalTab}
          onChange={setActiveTacticalTab}
          ariaLabel="Takım oyun profili kategorileri"
          idPrefix="team-profile-tab"
        />

        <div role="tabpanel" id="team-profile-tabpanel" aria-labelledby={`team-profile-tab-${activeTacticalTab}`}>
        {activeTacticalTab === 'game-state' ? (
          scenariosLoading ? (
            <Skeleton className="h-48 w-full" />
          ) : !scenarioProfile?.matches ? (
            <EmptyState icon={Activity} title="Maç akışı yok" description="Bu dönem için maç akışı bulunamadı." />
          ) : (
            <div className="space-y-4">
              <p className="max-w-3xl text-sm text-text-secondary">{teamComment()}</p>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                {[
                  ['level', 'Skor eşit'],
                  ['leading', 'Öndeyken'],
                  ['trailing', 'Gerideyken'],
                ].map(([key, label]) => {
                  const state = scenarioProfile.states?.[key];
                  return (
                    <Card as="div" key={key}>
                      <div className="flex items-center justify-between gap-2">
                        <h5 className="text-sm font-semibold text-text-primary">{label}</h5>
                        <span className="text-xs tabular-nums text-text-muted">{formatNumber(state?.minutes || 0)} dk</span>
                      </div>
                      <div className="grid grid-cols-2 gap-3 mt-4">
                        {[
                          ['shots', 'Şut'],
                          ['corners', 'Korner'],
                        ].map(([type, metricLabel]) => {
                          const rateKey = `${type}_per_90`;
                          const qualified = state?.[`${rateKey}_qualified`];
                          return (
                            <div key={type}>
                              <p className="text-xs font-semibold text-text-secondary">{metricLabel} / 90 dk</p>
                              {qualified ? (
                                <>
                                  <p className="text-xl font-semibold text-text-primary mt-1">{formatNumber(state[rateKey])}</p>
                                  <p className="text-xs text-text-tertiary mt-1">Lig ort. {state[`${rateKey}_league_average`] == null ? '-' : formatNumber(state[`${rateKey}_league_average`])}</p>
                                </>
                              ) : (
                                <p className="text-xs text-text-muted mt-2">Yeterli dakika yok</p>
                              )}
                            </div>
                          );
                        })}
                      </div>
                    </Card>
                  );
                })}
              </div>
              <p className="max-w-3xl text-xs text-text-tertiary">
                Oranlar ilgili skor durumunda oynanan dakikalar 90 dakikaya ölçeklenerek hesaplanır. Karşılaştırma için en az 90 dakika gerekir; yüksek tempo tek başına etkinlik veya neden göstermez.
              </p>
            </div>
          )
        ) : tacticsLoading ? (
          <Skeleton className="h-56 w-full" />
        ) : !tacticalProfile?.matches ? (
          <EmptyState icon={Activity} title="Yetersiz veri" description="Bu dönem için yeterli maç verisi yok." />
        ) : (
          <div className="space-y-4">
            <div className="max-w-3xl space-y-1">
              <p className="text-sm text-text-secondary">{teamComment()}</p>
              {tacticalProfile.matches < LOW_SAMPLE_MATCHES && (
                <p className="text-xs text-status-warning-text">
                  Seçili dönemde yalnızca {tacticalProfile.matches} maç var; karşılaştırmalar değişken olabilir.
                </p>
              )}
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4 gap-3">
              {activeTacticalTab === 'general' && tacticalProfile.formations?.length > 0 && (
                <Card as="div">
                  <p className="text-xs font-semibold leading-4 text-text-secondary">Kullanılan diziliş</p>
                  <ul className="mt-3 space-y-1.5">
                    {tacticalProfile.formations.map(item => (
                      <li key={item.formation} className="flex items-baseline justify-between gap-2">
                        <span className="text-2xl font-semibold leading-none tabular-nums text-text-primary">{item.formation}</span>
                        <span className="text-xs text-text-secondary tabular-nums">{item.matches}/{tacticalProfile.matches} maç</span>
                      </li>
                    ))}
                  </ul>
                  <p className="mt-3 text-xs text-text-tertiary">Maça başlanan diziliş; maç içi değişiklikleri göstermez.</p>
                </Card>
              )}
              {activeTab.keys.filter(hasMetricData).map(key => (
                <TeamTacticalMetric key={key} metric={tacticalProfile.metrics?.[key]} totalMatches={tacticalProfile.matches} />
              ))}
            </div>
            <p className="max-w-3xl text-xs text-text-tertiary">
              {TAB_NOTES[activeTacticalTab] ? `${TAB_NOTES[activeTacticalTab]} ` : ''}
              {activeTab.explanation} “Lig p80”, değerin lig takımlarının yaklaşık %80’inden yüksek olduğu yüzdelik dilimi anlatır.
              {activeTacticalTab === 'defense' && ' Düşük PPDA daha yoğun pres anlamına gelir.'}
            </p>
            {activeTacticalTab === 'attack' && (
              <section className="mt-6 border-t border-border-light pt-5" aria-labelledby="team-attacking-leaders-title">
                <div className="mb-3">
                  <h4 id="team-attacking-leaders-title" className="text-sm font-semibold text-text-primary">Ofansif reytingde öne çıkan 3 oyuncu</h4>
                  <p className="mt-1 text-xs leading-4 text-text-secondary">
                    Reyting; 90 dakika başına {hasShotAssists ? 'şut pası, şut, asist ve gol' : 'şut, asist ve gol'} oranlarının takım içindeki en yüksek oranlara göre eşit ağırlıklı puanıdır. En az 180 dakika oynayanlar sıralanır.
                  </p>
                </div>
                {attackersLoading ? (
                  <div className="grid grid-cols-1 gap-3 md:grid-cols-3" role="status" aria-label="Oyuncu katkıları hesaplanıyor">
                    {[0, 1, 2].map(i => <Skeleton key={i} className="h-36 w-full" />)}
                  </div>
                ) : !attackingLeaders?.available ? (
                  <EmptyState
                    compact
                    icon={Users}
                    title="Oyuncu verisi yok"
                    description={attackingLeaders?.reason || 'Bu sezon için oyuncu bazlı hücum verisi bulunamadı.'}
                  />
                ) : (
                  <>
                    <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                      {attackingLeaders.players.map(player => {
                        const clickable = Boolean(onSelectPlayer && player.id != null);
                        return (
                          <Card
                            as="article"
                            key={player.id}
                            hoverable={clickable}
                            className={clickable ? 'cursor-pointer' : ''}
                            onClick={clickable ? () => onSelectPlayer(player.id) : undefined}
                          >
                            <div className="flex items-center gap-3">
                              <PlayerAvatar
                                player={player}
                                shape="circle"
                                size="w-11 h-11 text-xs"
                                fallback="initials"
                                className="border-border bg-background-tertiary shrink-0"
                              />
                              <div className="min-w-0 flex-1">
                                <p className="truncate text-xs font-semibold text-text-primary" title={player.name}>{player.name}</p>
                                <p className="mt-0.5 text-xs text-text-secondary">{getPositionLabel(player.position)} · {player.appearances} maç · {formatNumber(player.minutes)} dk</p>
                              </div>
                              <div className="text-right">
                                <p className="text-xs font-semibold text-text-muted">Reyting /100</p>
                                <p className="text-xl font-semibold tabular-nums text-text-primary">{formatNumber(player.rating)}</p>
                              </div>
                            </div>
                            <div className={`mt-4 grid ${hasShotAssists ? 'grid-cols-4' : 'grid-cols-3'} divide-x divide-border-light border-t border-border-light pt-3`}>
                              {[
                                ...(hasShotAssists ? [['Şut pası', player.shot_assists]] : []),
                                ['Şut', player.shots],
                                ['Asist', player.assists],
                                ['Gol', player.goals],
                              ].map(([label, value]) => (
                                <div key={label} className="px-1 text-center first:pl-0 last:pr-0">
                                  <p className="text-base font-semibold tabular-nums text-text-primary">{formatNumber(value)}</p>
                                  <p className="mt-0.5 text-xs text-text-secondary">{label}</p>
                                </div>
                              ))}
                            </div>
                          </Card>
                        );
                      })}
                    </div>
                    {hasShotAssists && (
                      <p className="mt-2 text-xs leading-4 text-text-muted">
                        Şut pası, şut olayında doğrudan asist yapan olarak kaydedilen oyuncuyu sayar; bu, tüm yaratılan fırsatların resmi toplamı değildir.
                        {attackingLeaders.shot_assist_coverage_pct != null && ` Takım şutlarının %${formatNumber(attackingLeaders.shot_assist_coverage_pct)} kadarında bu bilgi mevcut.`}
                      </p>
                    )}
                  </>
                )}
              </section>
            )}
          </div>
        )}
        </div>
        </section>
      )}
    </>
  );
}
