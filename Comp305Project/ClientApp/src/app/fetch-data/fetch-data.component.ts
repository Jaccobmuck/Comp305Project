import { Component, Inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';

@Component({
  selector: 'app-fetch-data',
  templateUrl: './fetch-data.component.html'
})
export class FetchDataComponent {
  public products: Products[] = [];

  constructor(private http: HttpClient, @Inject('BASE_URL') private baseUrl: string) {
    this.fetchData();
  }
  fetchData() {
    this.http.get<Products[]>(this.baseUrl + 'api/product/getItems').subscribe(result => {
      console.log("list of recieved products: ", result);
      this.products = result.map(product => ({
        ...product,
        name: product.name !== "null" ? product.name : 'Not found',

      }));
      //this.products = result;
    }, error => console.error(error));
  }
  deleteItem(productId: number) {
    this.http.delete(this.baseUrl + 'api/product/deleteItem/${productId}').subscribe(result => {
      console.log("product Deleted");
      this.fetchData(); // refreshes the table
    }, error => console.error(error));
  }
}

interface Products {
  productId: number;
  name: string;
  description: string;
  price: number;
  stock: number;
  dateAdded: string;
  dateUpdated: string;
}
/*
        public Int64 ProductId { get; set; }
        public string? Name { get; set; } 
        public string? Description { get; set; }
        public decimal? Price { get; set; }
        public Int64? Stock { get; set; }
        public DateTime dateAdded { get; set; }
        public DateTime dateUpdated { get; set; }


 */
