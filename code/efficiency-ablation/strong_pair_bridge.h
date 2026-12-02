#pragma once
#include <Python.h>
#include <chrono>
#include <cstdlib>
#include <stdexcept>
#include <nlohmann/json.hpp>
namespace strong_pair_bridge {
inline const bool enabled=std::getenv("STRONG_PAIR")!=nullptr;
inline long long calls=0, exact=0, fallback=0, errors=0;
inline double total_us=0, model_us=0, solve_us=0;
inline PyObject* fn=nullptr;
inline void init(){
 if(fn)return;
 Py_Initialize();
 const char* dirs[]={std::getenv("STRONG_PAIR_SITE"),std::getenv("STRONG_PAIR_MODULE")};
 for(const char* dir:dirs)if(dir){PyObject*s=PyUnicode_FromString(dir);PyList_Insert(PySys_GetObject("path"),0,s);Py_DECREF(s);}
 PyObject*m=PyImport_ImportModule("strong_pair");
 if(!m)throw std::runtime_error("strong_pair_import");
 fn=PyObject_GetAttrString(m,"evaluate");Py_DECREF(m);
 if(!fn||!PyCallable_Check(fn))throw std::runtime_error("strong_pair_callable");
}
template<class Profiles>long long compute(const Profiles& profiles,int K){
 auto start=std::chrono::steady_clock::now();calls++;long long value=-1;
 try{
  init();PyObject*list=PyList_New(profiles.size()*2*K);Py_ssize_t j=0;
  for(const auto&row:profiles){for(auto x:row.second.F)PyList_SET_ITEM(list,j++,PyLong_FromLongLong(x));for(auto x:row.second.B)PyList_SET_ITEM(list,j++,PyLong_FromLongLong(x));}
  PyObject*k=PyLong_FromLong(K);PyObject*r=PyObject_CallFunctionObjArgs(fn,list,k,nullptr);Py_DECREF(list);Py_DECREF(k);
  if(!r)throw std::runtime_error("strong_pair_call");
  value=PyLong_AsLongLong(PyTuple_GetItem(r,0));
  model_us+=1e6*PyFloat_AsDouble(PyTuple_GetItem(r,2));solve_us+=1e6*PyFloat_AsDouble(PyTuple_GetItem(r,3));
  Py_DECREF(r);if(PyErr_Occurred())throw std::runtime_error("strong_pair_result");
  if(value>=0)exact++;else fallback++;
 }catch(...){if(PyErr_Occurred()){PyErr_Print();PyErr_Clear();}errors++;fallback++;value=-1;}
 total_us+=std::chrono::duration<double,std::micro>(std::chrono::steady_clock::now()-start).count();return value;
}
inline void report(){std::cout<<"strong_pair_stats="<<nlohmann::json({{"calls",calls},{"exact",exact},{"fallback",fallback},{"errors",errors},{"total_us",total_us},{"model_us",model_us},{"solve_us",solve_us}}).dump()<<'\n';}
}
