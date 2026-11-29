const PLATES=['C','M','Y','K'];

// The correction for a re-measured sheet builds on the one already applied:
// C_total = C_applied ∘ C_new (rotation about the same paper centre).
export function composeCorrections(applied,next) {
    if(!applied) return next;
    return applied.map(([dx1,dy1,a1],i) => {
        const [dx2,dy2,a2]=next[i];
        const r=a1*Math.PI/180, c=Math.cos(r), s=Math.sin(r);
        return [dx1+c*dx2-s*dy2, dy1+s*dx2+c*dy2, a1+a2];
    });
}

export function review(panel,data) {
    panel.replaceChildren();
    if(!data) return;
    const table=document.createElement('table');
    const head=document.createElement('thead');
    head.innerHTML='<tr><th>Plate</th><th>Targets</th><th>dx</th><th>dy</th><th>Angle</th><th>Residual</th></tr>';
    const body=document.createElement('tbody');
    for(const name of PLATES) {
        const p=data.plates[name];
        const row=document.createElement('tr');
        for(const text of [name,`${p.found}/4`,p.dx.toFixed(2),p.dy.toFixed(2),
                           `${p.angle.toFixed(2)}°`,`${p.residual.toFixed(2)} px`]) {
            const cell=document.createElement('td');
            cell.textContent=text;
            row.append(cell);
        }
        body.append(row);
    }
    table.append(head,body);
    const note=document.createElement('p');
    note.textContent=`Test print · corrected mark spread ${data.verification.spread.toFixed(2)} px (limit 0.5 px).`;
    panel.append(table,note);
}

export function appliedLine(target,applied) {
    if(!applied) { target.textContent=''; return; }
    target.textContent='Applied corrections · '+applied.map(([dx,dy,a],i) =>
        `${PLATES[i]} (${dx.toFixed(2)}, ${dy.toFixed(2)}, ${a.toFixed(2)}°)`).join(' · ');
}
