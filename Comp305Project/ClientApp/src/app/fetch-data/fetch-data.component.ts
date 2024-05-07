import { Component, Inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';

@Component({
  selector: 'app-fetch-data',
  templateUrl: './fetch-data.component.html',
  styleUrls: ['./fetch-data.component.css'],
})
export class FetchDataComponent {
  public products: Products[] = [];

  constructor(private http: HttpClient, @Inject('BASE_URL') private baseUrl: string) {
    this.fetchData();
  }

  fetchData() {
    this.http.get<Products[]>(this.baseUrl + 'api/product/getItems').subscribe(result => {
      console.log("list of received products: ", result);
      // null checking 
      this.products = result.map(product => ({
        ...product,
        name: product.name !== "null" ? product.name : 'Not found',
        description: product.description !== null ? product.description : 'Not Found',
        price: product.price !== null ? Number(product.price) : 'Not Found' as unknown as number, 
        stock: product.stock !== null ? Number(product.stock) : 'Not Found' as unknown as number,
        // for price and stock you have to say that its a number by saying Number(__________) and marking it as an unknown 
      }));
    }, error => console.error(error));
  }

  postItem() {
    /*
      descriptionTextArea
      descriptionTextArea
      stockTextArea */
    const name = (document.getElementById('nameTextArea') as HTMLTextAreaElement).value;
    const description = (document.getElementById('descriptionTextArea') as HTMLTextAreaElement).value;
    const price = (document.getElementById('priceTextArea') as HTMLTextAreaElement).value;
    const stock = (document.getElementById('stockTextArea') as HTMLTextAreaElement).value;

    const newItem = { name, description, price, stock };

    this.http.post(this.baseUrl + 'api/product/PostItems', newItem).subscribe(response => {
      console.log('item posted correctly', newItem);
    },
      error => {
        console.error('Error adding item', error)
      }
    );
  }

  deleteItem(productId: number) {                           // grabs the current id and passes it to the delete item method 
    this.http.delete(this.baseUrl + `api/product/deleteItem/${productId}`).subscribe(result => {
      console.log("product Deleted");
      this.fetchData(); // refreshes the table
    }, error => console.error(error));
  }

  refreshPage() { // simple refresh page method, called upon the button click
    this.fetchData();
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
