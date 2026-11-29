export function proofSettings(form,corrections) {
    const fields=new FormData(form);
    const numeric=key => Number(fields.get(key));
    return {black:numeric('black'),ink:numeric('ink'),cell:numeric('cell'),paper:fields.get('paper'),
        offsets:['C','M','Y','K'].map(id => [numeric(id+'x'),numeric(id+'y')]),
        angles:['C','M','Y','K'].map(id => numeric(id+'a')),
        corrections:corrections ?? [[0,0,0],[0,0,0],[0,0,0],[0,0,0]]};
}
