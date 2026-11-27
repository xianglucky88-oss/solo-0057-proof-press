export function metrics(target, values) {
    target.replaceChildren(...[['Separated',values.separated],['Registered',values.registered]].map(([label,data]) => {
        const row=document.createElement('p');
        const values=['C','M','Y','K'].map((name,i) => `${name} ${data.means[i].toFixed(1)}%`);
        row.textContent=`${label} · ${values.join(' · ')} · Peak ${data.maximum.toFixed(1)}%`;
        return row;
    }));
}
