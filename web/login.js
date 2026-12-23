"use strict";
const form=document.querySelector("#login-form");
const button=document.querySelector("#submit");
const error=document.querySelector("#error");
form.addEventListener("submit",async event=>{
    event.preventDefault();
    error.textContent="";
    button.disabled=true;
    try{
        const response=await fetch("/api/login",{
            method:"POST",credentials:"same-origin",
            headers:{"Content-Type":"application/json"},
            body:JSON.stringify({username:form.elements.username.value,password:form.elements.password.value})
        });
        if(!response.ok){
            const data=await response.json();
            throw new Error(data.error||"Sign in failed");
        }
        location.replace("/");
    }catch(err){
        error.textContent=err.message||"Sign in failed";
        button.disabled=false;
    }
});
