export function proofSettings(form) {
    const fields=new FormData(form);
    const numeric=key => Number(fields.get(key));
    return {black:numeric('black'),ink:numeric('ink'),cell:numeric('cell'),paper:fields.get('paper'),offsets:['C','M','Y','K'].map(id => [numeric(id+'x'),numeric(id+'y')])};
}
