# Saved observations only. No engine imports or reruns.
import json, math, sys
from pathlib import Path
from statistics import median, fmean
import numpy as np

root = Path(sys.argv[1])
load = lambda f: json.loads(f.read_bytes())
scores = load(Path('study/light/results/fable/scored/starts.json'))
rows = {f.stem: load(f) for f in (root / 'records').glob('*.json')}
assert len(rows) == 372 and len(scores) == 12
lamps, masks = ('pN', 'pS', 'pW'), ('disp0', 'disp1', 'disp2')

def distance(a, b):
    return math.hypot(*[(x-y+64) % 128-64 for x,y in zip(a,b)])

def closure(a, b, goal):
    return 100 * (1 - distance(b,goal) / distance(a,goal))

def band(mass, gate):
    m,g = mass.astype(float), gate.squeeze().astype(float)
    assert m.shape == g.shape
    return 100 * np.average((.30 <= g) & (g <= .50), weights=m)

starts, pieces, largest, dark_pieces, wins, passed = {}, [], [], [], [], []
for seed, scored in scores.items():
    key = 's'+seed
    def get(label): return rows[key+'_'+label]
    def partial(g, p): return get('d040_'+g+'_'+p)
    def delta(j,p,g):
        trial = partial(g,p)
        t = trial['timeseries']
        return closure(t[0]['cent_total'], t[j]['cent_total'], trial['lamp_pos'])
    def count(t): return len(t['intact']['components'])
    dark = get('dark')['timeseries']
    dark_pieces.append(count(dark[-1]))
    tracers = get('paireddark')['timeseries']
    matched, init_light, counts20, zones = [], {}, [], {}
    with np.load(root/'starts'/(key+'.npz'),allow_pickle=False) as start:
        for group,layouts in [('scattered',masks),('core',['core']),('edge',['edge'])]:
            curves, inputs = [], []
            for g in layouts:
                for p in lamps:
                    r = partial(g,p)
                    inputs.append(r['initial_light']['per_total_mass'])
                    with np.load(root/'frames'/(r['case_id']+'.npz'),allow_pickle=False) as v:
                        assert list(v['times']) == [100,200,300]
                        curves.append([band(start['A0'].sum(axis=0),start['gate_'+g]),
                            *[band(m,b) for m,b in zip(v['a_tot'],v['gate'])],
                            band(v['final_a_tot'],v['final_gate'])])
                    if group != 'scattered': continue
                    t = r['timeseries']
                    assert [s['t'] for s in t] == list(range(0,401,20))
                    result = scored['layouts'][g]['lamps'][p]
                    assert [count(s) for s in t] == result['intact']['component_counts']
                    counts20.append(count(t[1]))
                    pieces.append(count(t[-1]))
                    largest.append(100*max(v['mass'] for v in t[-1]['intact']['components'])/t[-1]['mass'])
                    src,dst = [next(x['host_cent'] for x in s['dye_tracks'] if x['layout']==g) for s in [tracers[0],tracers[-1]]]
                    assert distance(src,t[0]['cent_blind']) < 1e-6
                    ref = closure(src,dst,r['lamp_pos'])
                    lit = closure(t[0]['cent_blind'],t[-1]['cent_blind'],r['lamp_pos'])
                    assert abs(lit-100*result['blind_approach']) < 1e-7
                    assert abs(ref-100*result['same_blind_dark_approach']) < 1e-7
                    matched.append(lit-ref)
                    wins.append(lit>ref)
                    passed.append(result['status']=='pass')
            zones[group] = np.mean(curves,axis=0).tolist()
            init_light[group] = fmean(inputs)
    init_light['dim'] = fmean(get('dim040_'+p)['initial_light']['per_total_mass'] for p in lamps)
    a0 = dark[0]['intact']
    contrast = [fmean(delta(j,p,'edge')-delta(j,p,'core') for p in lamps) for j in range(21)]
    assert abs(contrast[-1]-100*scored['edge_minus_core_mean']) < 1e-7
    starts[seed] = dict(start_pieces=count(dark[0]), start_largest_pct=100*a0['components'][0]['mass']/a0['total_mass'],
        start_suitable=scored['start_suitable'], scattered_pieces_at_20=counts20, dark_pieces_at_20=count(dark[1]),
        scattered_minus_dark_blind_pp=fmean(matched), edge_minus_core_pp=contrast, initial_input=init_light,
        mass_at_30_to_50_pct_sensitivity=zones)

xs = list(starts.values())
median_curve = lambda g: np.median([s['mass_at_30_to_50_pct_sensitivity'][g] for s in xs],axis=0).tolist()
result = dict(label='Exploratory checks on existing observations, not new decisions',
    n_starts=len(xs), trials_scattered=len(pieces), blind_closer_than_matched_dark=sum(wins), all_material_checks_single_lamp=sum(passed),
    median_blind_gain_over_dark_pp=median(s['scattered_minus_dark_blind_pp'] for s in xs),
    initial_multiple=sum(s['start_pieces']>1 for s in xs), initial_single_under_80=sum(s['start_pieces']==1 and s['start_largest_pct']<80 for s in xs),
    suitable_seeds=[k for k,s in starts.items() if s['start_suitable']],
    scattered_end_piece_count_min_median_max=[min(pieces),median(pieces),max(pieces)], median_final_largest_pct=median(largest),
    multi_piece_dark_ends=sum(k>1 for k in dark_pieces),
    edge_more_initial_light=sum(s['initial_input']['edge']>s['initial_input']['core'] for s in xs),
    edge_closes_more_despite_lower_initial_input=sum(s['initial_input']['edge']<s['initial_input']['core'] and s['edge_minus_core_pp'][-1]>0 for s in xs),
    input_means={g:fmean(s['initial_input'][g] for s in xs) for g in ('edge','core','scattered','dim')},
    steps=list(range(0,401,20)), edge_wins_by_step=[sum(s['edge_minus_core_pp'][j]>0 for s in xs) for j in range(21)],
    median_edge_gain_pp_by_step=[median(s['edge_minus_core_pp'][j] for s in xs) for j in range(21)],
    band_steps=[0,100,200,300,400],median_mass_pct_in_band={g:median_curve(g) for g in ('scattered','edge','core')},
    per_start=starts)
print(json.dumps(result, indent=2, allow_nan=False))
