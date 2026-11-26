import { api } from '../api/workspace.js';
import { empty, heading } from '../components/common/heading.js';
import { status } from '../components/common/status.js';
import { table } from '../components/common/table.js';
import { registrationStatuses } from '../constants/enums.js';
import { escapeHtml as e, timeText } from '../utils/format.js';

function basisPanel(detail) {
  const basis = detail.basis || {};
  const measured = detail.measurement || {};
  const ranges = basis.interval || {};
  const fields = Object.keys(measured);
  return `<div class="basis">
    <dl class="meta">
      <dt>当时生效校准</dt><dd><a href="#calibrations/${detail.calibration_id}">${e(detail.calibration_id.slice(0, 8))}</a></dd>
      <dt>树签名</dt><dd><code>${e(basis.tree_signature || '—')}</code></dd>
      <dt>入册判定</dt><dd>${e(basis.decision || '—')}</dd>
    </dl>
    <table>
      <thead><tr><th scope="col">字段</th><th scope="col">实测</th><th scope="col">误差范围</th></tr></thead>
      <tbody>${fields.map(key => `<tr><td>${e(key)}</td><td>${e(measured[key])}</td>
        <td>${e((basis.tolerance?.[key] ?? '—'))}${ranges[key] ? ` · [${e(ranges[key][0])}, ${e(ranges[key][1])}]` : ''}</td></tr>`).join('')}</tbody>
    </table>
    <h3>可达叶子与判定</h3>
    ${basis.leaves?.length ? `<ul class="leaves">${basis.leaves.map(leaf =>
      `<li><span class="status s-${leaf.decision === '可用' ? 'succeeded' : 'hold'}">${e(leaf.decision)}</span>
      <span>历史补拍 ${e(leaf.risk)}%</span><span class="muted">${e(leaf.path)}</span></li>`).join('')}</ul>` :
      '<p class="muted">该判定没有可达叶子（相机误差范围缺失，交编辑复测）。</p>'}
  </div>`;
}

export async function registrationsPage(profile, account, id) {
  const items = await api.registrations('');
  const active = id ? await api.registration(id) : (items[0] && await api.registration(items[0].sample_id));
  const selector = items.map(item => `<a class="version ${active?.sample_id === item.sample_id ? 'current' : ''}"
    href="#registrations/${e(item.sample_id)}"><strong>${e(item.sample_id)}</strong>
    <span>${e(registrationStatuses[item.status] || item.status)} · ${e(item.latest_decision || item.decision)}</span></a>`).join('');
  return {
    html: heading('志愿手册入册台账', '每张已入册照片的判定依据、当时校准与后续检查。') +
      `<div class="board"><aside class="side"><h2>照片台账</h2>${selector || '<p>尚无入册记录</p>'}
      <p class="muted">停用的照片已从手册撤下，待补拍或编辑复测后重新入册。</p></aside>
      <section class="work">${active ? `<div class="work-head"><div><h2>${e(active.sample_id)}</h2>
        <p class="muted">${e(active.station)} · ${e(active.camera)} · 入册人 ${e(active.registered_by)} · ${e(timeText(active.registered_at))}</p></div>
        ${status(active.status)}</div>
        ${active.suspended_reason ? `<p class="muted">停用原因：${e(active.suspended_reason)}</p>` : ''}
        ${basisPanel(active)}
        <h3>判定依据时间线</h3>
        ${active.checks.length ? table([
          {key:'created_at',label:'时间'}, {key:'action',label:'动作'},
          {key:'decision',label:'判定'}, {key:'calibration_id',label:'校准'},
          {key:'actor',label:'操作者'},
        ], active.checks, (row, column, value) => {
          if (column.key === 'created_at') return e(timeText(value));
          if (column.key === 'action') return e({ registered: '入册', rereleased: '重新放行', suspended: '停用' }[value] || value);
          if (column.key === 'calibration_id') return `<a href="#calibrations/${value}">${e(value.slice(0, 8))}</a>`;
          return e(value);
        }) : '<p class="muted">暂无检查记录。</p>'}` :
        empty('还没有入册照片', '复核员在派发页签发后，误差范围内全部叶子判可用的照片可自动放行。')}
      </section></div>`,
  };
}
