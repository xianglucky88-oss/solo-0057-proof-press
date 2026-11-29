export function proofSettings(form) {
    const fields=new FormData(form);
    const numeric=key => Number(fields.get(key));
    const settings={black:numeric('black'),ink:numeric('ink'),cell:numeric('cell'),paper:fields.get('paper'),offsets:['C','M','Y','K'].map(id => [numeric(id+'x'),numeric(id+'y')])};
    if(fields.get('film')!==null) {
        const hex=fields.get('overprint');
        settings.film={pair:[fields.get('filmA'),fields.get('filmB')],overprint:[1,3,5].map(i => parseInt(hex.slice(i,i+2),16))};
    }
    return settings;
}
