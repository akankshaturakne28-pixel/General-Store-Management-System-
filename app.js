function addItem(){
 const box=document.getElementById('items');
 const template=document.querySelector('.bill-row');
 const clone=template.cloneNode(true);
 clone.querySelector('select').value='';
 clone.querySelector('input').value=1;
 clone.querySelector('.price').value='';
 clone.querySelector('.amount').innerText='₹0.00';
 box.appendChild(clone);
}
function removeItem(btn){
 const rows=document.querySelectorAll('.bill-row');
 if(rows.length>1){btn.closest('.bill-row').remove(); calculateTotal();}
}
function updatePrice(sel){
 const row=sel.closest('.bill-row');
 const opt=sel.options[sel.selectedIndex];
 const price=opt ? parseFloat(opt.dataset.price||0) : 0;
 const stock=opt ? parseInt(opt.dataset.stock||0) : 0;
 row.querySelector('.price').value=price.toFixed(2);
 row.querySelector('.qty').max=stock;
 row.querySelector('.stock').innerText=stock ? 'Stock: '+stock : '';
 calculateTotal();
}
function calculateTotal(){
 let total=0;
 document.querySelectorAll('.bill-row').forEach(row=>{
   const p=parseFloat(row.querySelector('.price').value||0);
   const q=parseInt(row.querySelector('.qty').value||0);
   row.querySelector('.amount').innerText='₹'+(p*q).toFixed(2);
   total+=p*q;
 });
 const t=document.getElementById('grandTotal');
 if(t)t.innerText='₹'+total.toFixed(2);
}
document.addEventListener('input',e=>{if(e.target.classList.contains('qty'))calculateTotal();});
